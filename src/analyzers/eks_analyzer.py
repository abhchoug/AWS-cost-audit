import json
from typing import Dict, List
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta

class EKSAnalyzer:
    def __init__(self, aws_session):
        """Initialize EKS analyzer with AWS session"""
        self.aws_session = aws_session
        self.logger = logging.getLogger(__name__)
        
    def analyze_clusters(self, region: str = None) -> List[Dict]:
        """Analyze EKS clusters for cost optimization opportunities with parallel processing"""
        clusters_analysis = []
        
        try:
            regions = [region] if region else self.aws_session.get_available_regions('eks')
            
            # Use parallel processing for better performance
            with ThreadPoolExecutor(max_workers=6) as executor:
                future_to_region = {
                    executor.submit(self._analyze_region_clusters, reg): reg 
                    for reg in regions
                }
                
                for future in as_completed(future_to_region):
                    reg = future_to_region[future]
                    try:
                        region_clusters = future.result()
                        clusters_analysis.extend(region_clusters)
                    except Exception as e:
                        self.logger.warning(f"Could not analyze EKS clusters in region {reg}: {str(e)}")
        
        except Exception as e:
            self.logger.error(f"Error analyzing EKS clusters: {str(e)}")
        
        return clusters_analysis
    
    def _analyze_region_clusters(self, region: str) -> List[Dict]:
        """Analyze EKS clusters in a specific region"""
        region_clusters = []
        
        try:
            eks_client = self.aws_session.get_client('eks', region)
            ec2_client = self.aws_session.get_client('ec2', region)
            cloudwatch = self.aws_session.get_client('cloudwatch', region)
            
            # List clusters
            clusters_response = eks_client.list_clusters()
            cluster_names = clusters_response.get('clusters', [])
            
            # Process clusters in parallel within the region
            with ThreadPoolExecutor(max_workers=4) as cluster_executor:
                cluster_futures = {
                    cluster_executor.submit(self._analyze_cluster, eks_client, ec2_client, cloudwatch, cluster_name, region): cluster_name
                    for cluster_name in cluster_names
                }
                
                for cluster_future in as_completed(cluster_futures):
                    try:
                        cluster_info = cluster_future.result()
                        if cluster_info:
                            region_clusters.append(cluster_info)
                    except Exception as e:
                        cluster_name = cluster_futures[cluster_future]
                        self.logger.warning(f"Error analyzing EKS cluster {cluster_name} in {region}: {str(e)}")
                        
        except Exception as e:
            self.logger.warning(f"Error analyzing EKS clusters in region {region}: {str(e)}")
        
        return region_clusters
    
    def _analyze_cluster(self, eks_client, ec2_client, cloudwatch, cluster_name: str, region: str) -> Dict:
        """Analyze individual EKS cluster"""
        try:
            # Get cluster details
            cluster_response = eks_client.describe_cluster(name=cluster_name)
            cluster = cluster_response['cluster']
            
            # Get node groups
            nodegroups_response = eks_client.list_nodegroups(clusterName=cluster_name)
            nodegroups_analysis = []
            
            total_nodes = 0
            total_cpu_utilization = 0
            total_memory_utilization = 0
            
            for ng_name in nodegroups_response.get('nodegroups', []):
                ng_analysis = self._analyze_nodegroup(
                    eks_client, ec2_client, cloudwatch, cluster_name, ng_name, region
                )
                nodegroups_analysis.append(ng_analysis)
                total_nodes += ng_analysis.get('current_capacity', 0)
            
            # Calculate average utilization
            if nodegroups_analysis:
                total_cpu_utilization = sum(ng.get('avg_cpu_utilization', 0) for ng in nodegroups_analysis)
                total_memory_utilization = sum(ng.get('avg_memory_utilization', 0) for ng in nodegroups_analysis)
                avg_cpu_utilization = total_cpu_utilization / len(nodegroups_analysis)
                avg_memory_utilization = total_memory_utilization / len(nodegroups_analysis)
            else:
                avg_cpu_utilization = 0
                avg_memory_utilization = 0
            
            # Determine optimization recommendations
            recommendations = []
            if avg_cpu_utilization < 20:
                recommendations.append("Consider downsizing node groups - CPU utilization is very low")
            if avg_memory_utilization < 20:
                recommendations.append("Consider downsizing node groups - Memory utilization is very low")
            if total_nodes == 0:
                recommendations.append("Cluster appears to have no active nodes - consider deletion if unused")
            
            return {
                'cluster_name': cluster_name,
                'region': region,
                'status': cluster.get('status'),
                'version': cluster.get('version'),
                'platform_version': cluster.get('platformVersion'),
                'created_at': cluster.get('createdAt'),
                'endpoint': cluster.get('endpoint'),
                'total_nodes': total_nodes,
                'avg_cpu_utilization': round(avg_cpu_utilization, 2),
                'avg_memory_utilization': round(avg_memory_utilization, 2),
                'nodegroups': nodegroups_analysis,
                'recommendations': recommendations,
                'cost_optimization_potential': 'High' if avg_cpu_utilization < 30 or avg_memory_utilization < 30 else 'Medium' if avg_cpu_utilization < 50 else 'Low'
            }
            
        except Exception as e:
            self.logger.error(f"Error analyzing cluster {cluster_name}: {str(e)}")
            return {}
    
    def _analyze_nodegroup(self, eks_client, ec2_client, cloudwatch, cluster_name: str, nodegroup_name: str, region: str) -> Dict:
        """Analyze individual node group"""
        try:
            # Get node group details
            ng_response = eks_client.describe_nodegroup(
                clusterName=cluster_name,
                nodegroupName=nodegroup_name
            )
            nodegroup = ng_response['nodegroup']
            
            scaling_config = nodegroup.get('scalingConfig', {})
            
            # Get CloudWatch metrics for CPU and memory utilization
            avg_cpu_utilization = self._get_average_metric(
                cloudwatch, 'AWS/EKS', 'cluster_cpu_utilization', 
                [{'Name': 'ClusterName', 'Value': cluster_name}]
            )
            
            avg_memory_utilization = self._get_average_metric(
                cloudwatch, 'AWS/EKS', 'cluster_memory_utilization',
                [{'Name': 'ClusterName', 'Value': cluster_name}]
            )
            
            return {
                'nodegroup_name': nodegroup_name,
                'instance_types': nodegroup.get('instanceTypes', []),
                'ami_type': nodegroup.get('amiType'),
                'capacity_type': nodegroup.get('capacityType'),
                'current_capacity': scaling_config.get('desiredSize', 0),
                'min_capacity': scaling_config.get('minSize', 0),
                'max_capacity': scaling_config.get('maxSize', 0),
                'avg_cpu_utilization': avg_cpu_utilization,
                'avg_memory_utilization': avg_memory_utilization,
                'status': nodegroup.get('status')
            }
            
        except Exception as e:
            self.logger.error(f"Error analyzing nodegroup {nodegroup_name}: {str(e)}")
            return {}
    
    def _get_average_metric(self, cloudwatch, namespace: str, metric_name: str, dimensions: List[Dict]) -> float:
        """Get average metric value from CloudWatch"""
        try:
            from datetime import datetime, timedelta
            
            end_time = datetime.utcnow()
            start_time = end_time - timedelta(days=7)  # Last 7 days
            
            response = cloudwatch.get_metric_statistics(
                Namespace=namespace,
                MetricName=metric_name,
                Dimensions=dimensions,
                StartTime=start_time,
                EndTime=end_time,
                Period=3600,  # 1 hour
                Statistics=['Average']
            )
            
            if response['Datapoints']:
                return sum(point['Average'] for point in response['Datapoints']) / len(response['Datapoints'])
            
        except Exception as e:
            self.logger.warning(f"Could not get metric {metric_name}: {str(e)}")
        
        return 0.0
