from typing import Dict, List
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta

class ECSAnalyzer:
    def __init__(self, aws_session):
        """Initialize ECS analyzer with AWS session"""
        self.aws_session = aws_session
        self.logger = logging.getLogger(__name__)
        
    def analyze_clusters(self, region: str = None) -> List[Dict]:
        """Analyze ECS clusters for cost optimization opportunities with parallel processing"""
        clusters_analysis = []
        
        try:
            regions = [region] if region else self.aws_session.get_available_regions('ecs')
            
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
                        self.logger.warning(f"Could not analyze ECS clusters in region {reg}: {str(e)}")
        
        except Exception as e:
            self.logger.error(f"Error analyzing ECS clusters: {str(e)}")
        
        return clusters_analysis
    
    def _analyze_region_clusters(self, region: str) -> List[Dict]:
        """Analyze ECS clusters in a specific region"""
        region_clusters = []
        
        try:
            ecs_client = self.aws_session.get_client('ecs', region)
            cloudwatch = self.aws_session.get_client('cloudwatch', region)
            
            # Get ECS clusters with pagination
            paginator = ecs_client.get_paginator('list_clusters')
            
            for page in paginator.paginate():
                cluster_arns = page.get('clusterArns', [])
                
                if cluster_arns:
                    # Get cluster details in batches
                    batch_size = 10  # ECS describe_clusters max is 100, but 10 is safer
                    for i in range(0, len(cluster_arns), batch_size):
                        batch_arns = cluster_arns[i:i + batch_size]
                        
                        try:
                            clusters_response = ecs_client.describe_clusters(
                                clusters=batch_arns,
                                include=['STATISTICS', 'ATTACHMENTS']
                            )
                            
                            # Process clusters in parallel within batch
                            with ThreadPoolExecutor(max_workers=4) as cluster_executor:
                                cluster_futures = {
                                    cluster_executor.submit(self._analyze_cluster, ecs_client, cloudwatch, cluster, region): cluster
                                    for cluster in clusters_response.get('clusters', [])
                                }
                                
                                for cluster_future in as_completed(cluster_futures):
                                    try:
                                        cluster_info = cluster_future.result()
                                        if cluster_info:
                                            region_clusters.append(cluster_info)
                                    except Exception as e:
                                        cluster = cluster_futures[cluster_future]
                                        cluster_name = cluster.get('clusterName', 'unknown')
                                        self.logger.warning(f"Error analyzing ECS cluster {cluster_name} in {region}: {str(e)}")
                                        
                        except Exception as e:
                            self.logger.warning(f"Error describing ECS clusters batch in {region}: {str(e)}")
                            
        except Exception as e:
            self.logger.warning(f"Error analyzing ECS clusters in region {region}: {str(e)}")
        
        return region_clusters
    
    def _analyze_cluster(self, ecs_client, cloudwatch, cluster_arn: str, region: str) -> Dict:
        """Analyze individual ECS cluster"""
        try:
            # Get cluster details
            clusters_response = ecs_client.describe_clusters(clusters=[cluster_arn])
            if not clusters_response.get('clusters'):
                return {}
                
            cluster = clusters_response['clusters'][0]
            cluster_name = cluster['clusterName']
            
            # Get services in the cluster
            services_response = ecs_client.list_services(cluster=cluster_arn)
            services_analysis = []
            
            total_running_tasks = 0
            total_pending_tasks = 0
            
            for service_arn in services_response.get('serviceArns', []):
                service_info = self._analyze_service(ecs_client, cloudwatch, cluster_arn, service_arn, region)
                services_analysis.append(service_info)
                total_running_tasks += service_info.get('running_count', 0)
                total_pending_tasks += service_info.get('pending_count', 0)
            
            # Get container instances
            container_instances_response = ecs_client.list_container_instances(cluster=cluster_arn)
            container_instances_count = len(container_instances_response.get('containerInstanceArns', []))
            
            # Calculate cluster utilization
            cluster_cpu_utilization = self._get_cluster_cpu_utilization(cloudwatch, cluster_name)
            cluster_memory_utilization = self._get_cluster_memory_utilization(cloudwatch, cluster_name)
            
            # Generate recommendations
            recommendations = []
            if cluster_cpu_utilization < 20:
                recommendations.append("Cluster CPU utilization is very low - consider consolidating workloads")
            if cluster_memory_utilization < 20:
                recommendations.append("Cluster memory utilization is very low - consider right-sizing")
            if total_running_tasks == 0 and container_instances_count > 0:
                recommendations.append("Cluster has container instances but no running tasks - consider terminating unused instances")
            if container_instances_count == 0 and total_running_tasks == 0:
                recommendations.append("Empty cluster detected - consider deletion if not needed")
            
            return {
                'cluster_name': cluster_name,
                'cluster_arn': cluster_arn,
                'region': region,
                'status': cluster.get('status'),
                'running_tasks_count': cluster.get('runningTasksCount', 0),
                'pending_tasks_count': cluster.get('pendingTasksCount', 0),
                'active_services_count': cluster.get('activeServicesCount', 0),
                'container_instances_count': container_instances_count,
                'cluster_cpu_utilization': cluster_cpu_utilization,
                'cluster_memory_utilization': cluster_memory_utilization,
                'services': services_analysis,
                'recommendations': recommendations,
                'cost_optimization_potential': self._assess_optimization_potential(
                    cluster_cpu_utilization, cluster_memory_utilization, total_running_tasks, container_instances_count
                )
            }
            
        except Exception as e:
            self.logger.error(f"Error analyzing cluster {cluster_arn}: {str(e)}")
            return {}
    
    def _analyze_service(self, ecs_client, cloudwatch, cluster_arn: str, service_arn: str, region: str) -> Dict:
        """Analyze individual ECS service"""
        try:
            # Get service details
            services_response = ecs_client.describe_services(
                cluster=cluster_arn,
                services=[service_arn]
            )
            
            if not services_response.get('services'):
                return {}
                
            service = services_response['services'][0]
            service_name = service['serviceName']
            
            # Get task definition
            task_def_arn = service.get('taskDefinition')
            task_definition = {}
            if task_def_arn:
                task_def_response = ecs_client.describe_task_definition(taskDefinition=task_def_arn)
                task_definition = task_def_response.get('taskDefinition', {})
            
            # Get service utilization metrics
            service_cpu_utilization = self._get_service_cpu_utilization(cloudwatch, service_name, cluster_arn.split('/')[-1])
            service_memory_utilization = self._get_service_memory_utilization(cloudwatch, service_name, cluster_arn.split('/')[-1])
            
            return {
                'service_name': service_name,
                'service_arn': service_arn,
                'status': service.get('status'),
                'running_count': service.get('runningCount', 0),
                'pending_count': service.get('pendingCount', 0),
                'desired_count': service.get('desiredCount', 0),
                'task_definition': {
                    'family': task_definition.get('family'),
                    'revision': task_definition.get('revision'),
                    'cpu': task_definition.get('cpu'),
                    'memory': task_definition.get('memory'),
                    'requires_compatibilities': task_definition.get('requiresCompatibilities', [])
                },
                'launch_type': service.get('launchType'),
                'platform_version': service.get('platformVersion'),
                'service_cpu_utilization': service_cpu_utilization,
                'service_memory_utilization': service_memory_utilization
            }
            
        except Exception as e:
            self.logger.error(f"Error analyzing service {service_arn}: {str(e)}")
            return {}
    
    def _get_cluster_cpu_utilization(self, cloudwatch, cluster_name: str) -> float:
        """Get cluster CPU utilization from CloudWatch"""
        return self._get_average_metric(
            cloudwatch, 'AWS/ECS', 'CPUUtilization',
            [{'Name': 'ClusterName', 'Value': cluster_name}]
        )
    
    def _get_cluster_memory_utilization(self, cloudwatch, cluster_name: str) -> float:
        """Get cluster memory utilization from CloudWatch"""
        return self._get_average_metric(
            cloudwatch, 'AWS/ECS', 'MemoryUtilization',
            [{'Name': 'ClusterName', 'Value': cluster_name}]
        )
    
    def _get_service_cpu_utilization(self, cloudwatch, service_name: str, cluster_name: str) -> float:
        """Get service CPU utilization from CloudWatch"""
        return self._get_average_metric(
            cloudwatch, 'AWS/ECS', 'CPUUtilization',
            [
                {'Name': 'ServiceName', 'Value': service_name},
                {'Name': 'ClusterName', 'Value': cluster_name}
            ]
        )
    
    def _get_service_memory_utilization(self, cloudwatch, service_name: str, cluster_name: str) -> float:
        """Get service memory utilization from CloudWatch"""
        return self._get_average_metric(
            cloudwatch, 'AWS/ECS', 'MemoryUtilization',
            [
                {'Name': 'ServiceName', 'Value': service_name},
                {'Name': 'ClusterName', 'Value': cluster_name}
            ]
        )
    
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
    
    def _assess_optimization_potential(self, cpu_util: float, memory_util: float, running_tasks: int, instances: int) -> str:
        """Assess the cost optimization potential"""
        if cpu_util < 20 or memory_util < 20 or (instances > 0 and running_tasks == 0):
            return 'High'
        elif cpu_util < 40 or memory_util < 40:
            return 'Medium'
        else:
            return 'Low'
