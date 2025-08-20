from typing import Dict, List
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta

class RDSAnalyzer:
    def __init__(self, aws_session):
        """Initialize RDS analyzer with AWS session"""
        self.aws_session = aws_session
        self.logger = logging.getLogger(__name__)
        
    def analyze_instances(self, region: str = None) -> List[Dict]:
        """Analyze RDS instances for cost optimization opportunities with parallel processing"""
        instances_analysis = []
        
        try:
            regions = [region] if region else self.aws_session.get_available_regions('rds')
            
            # Use parallel processing for better performance
            with ThreadPoolExecutor(max_workers=8) as executor:
                future_to_region = {
                    executor.submit(self._analyze_region_instances, reg): reg 
                    for reg in regions
                }
                
                for future in as_completed(future_to_region):
                    reg = future_to_region[future]
                    try:
                        region_instances = future.result()
                        instances_analysis.extend(region_instances)
                    except Exception as e:
                        self.logger.warning(f"Could not analyze RDS instances in region {reg}: {str(e)}")
        
        except Exception as e:
            self.logger.error(f"Error analyzing RDS instances: {str(e)}")
        
        return instances_analysis
    
    def _analyze_region_instances(self, region: str) -> List[Dict]:
        """Analyze RDS instances in a specific region"""
        region_instances = []
        
        try:
            rds_client = self.aws_session.get_client('rds', region)
            cloudwatch = self.aws_session.get_client('cloudwatch', region)
            
            # Get RDS instances with pagination
            paginator = rds_client.get_paginator('describe_db_instances')
            
            for page in paginator.paginate():
                for db_instance in page.get('DBInstances', []):
                    instance_info = self._analyze_instance(rds_client, cloudwatch, db_instance, region)
                    if instance_info:
                        region_instances.append(instance_info)
                        
        except Exception as e:
            self.logger.warning(f"Error analyzing RDS instances in region {region}: {str(e)}")
        
        return region_instances
    
    def analyze_clusters(self, region: str = None) -> List[Dict]:
        """Analyze RDS Aurora clusters for cost optimization opportunities"""
        clusters_analysis = []
        
        try:
            regions = [region] if region else self.aws_session.get_available_regions('rds')
            
            for reg in regions:
                try:
                    rds_client = self.aws_session.get_client('rds', reg)
                    cloudwatch = self.aws_session.get_client('cloudwatch', reg)
                    
                    # Get RDS clusters
                    clusters_response = rds_client.describe_db_clusters()
                    
                    for db_cluster in clusters_response.get('DBClusters', []):
                        cluster_info = self._analyze_cluster(rds_client, cloudwatch, db_cluster, reg)
                        if cluster_info:
                            clusters_analysis.append(cluster_info)
                            
                except Exception as e:
                    self.logger.warning(f"Could not analyze RDS clusters in region {reg}: {str(e)}")
                    continue
        
        except Exception as e:
            self.logger.error(f"Error analyzing RDS clusters: {str(e)}")
        
        return clusters_analysis
    
    def _analyze_instance(self, rds_client, cloudwatch, db_instance: Dict, region: str) -> Dict:
        """Analyze individual RDS instance"""
        try:
            db_instance_id = db_instance['DBInstanceIdentifier']
            
            # Get CloudWatch metrics
            cpu_utilization = self._get_average_metric(
                cloudwatch, 'AWS/RDS', 'CPUUtilization',
                [{'Name': 'DBInstanceIdentifier', 'Value': db_instance_id}]
            )
            
            database_connections = self._get_average_metric(
                cloudwatch, 'AWS/RDS', 'DatabaseConnections',
                [{'Name': 'DBInstanceIdentifier', 'Value': db_instance_id}]
            )
            
            read_iops = self._get_average_metric(
                cloudwatch, 'AWS/RDS', 'ReadIOPS',
                [{'Name': 'DBInstanceIdentifier', 'Value': db_instance_id}]
            )
            
            write_iops = self._get_average_metric(
                cloudwatch, 'AWS/RDS', 'WriteIOPS',
                [{'Name': 'DBInstanceIdentifier', 'Value': db_instance_id}]
            )
            
            # Generate recommendations
            recommendations = []
            if cpu_utilization < 10:
                recommendations.append("Very low CPU utilization - consider downsizing instance type")
            elif cpu_utilization < 20:
                recommendations.append("Low CPU utilization - consider downsizing instance type")
            
            if database_connections < 5:
                recommendations.append("Very few database connections - verify if instance is needed")
            
            if read_iops < 10 and write_iops < 10:
                recommendations.append("Very low I/O operations - instance may be underutilized")
            
            if db_instance.get('DBInstanceStatus') == 'stopped':
                recommendations.append("Instance is stopped - consider terminating if no longer needed")
            
            # Check for Multi-AZ when not needed
            if db_instance.get('MultiAZ') and cpu_utilization < 30:
                recommendations.append("Multi-AZ enabled for low-utilization instance - consider single AZ for cost savings")
            
            return {
                'db_instance_identifier': db_instance_id,
                'region': region,
                'db_instance_class': db_instance.get('DBInstanceClass'),
                'engine': db_instance.get('Engine'),
                'engine_version': db_instance.get('EngineVersion'),
                'db_instance_status': db_instance.get('DBInstanceStatus'),
                'allocated_storage': db_instance.get('AllocatedStorage'),
                'storage_type': db_instance.get('StorageType'),
                'multi_az': db_instance.get('MultiAZ', False),
                'publicly_accessible': db_instance.get('PubliclyAccessible', False),
                'backup_retention_period': db_instance.get('BackupRetentionPeriod'),
                'cpu_utilization': round(cpu_utilization, 2),
                'database_connections': round(database_connections, 2),
                'read_iops': round(read_iops, 2),
                'write_iops': round(write_iops, 2),
                'recommendations': recommendations,
                'cost_optimization_potential': self._assess_instance_optimization_potential(
                    cpu_utilization, database_connections, read_iops, write_iops
                )
            }
            
        except Exception as e:
            self.logger.error(f"Error analyzing RDS instance: {str(e)}")
            return {}
    
    def _analyze_cluster(self, rds_client, cloudwatch, db_cluster: Dict, region: str) -> Dict:
        """Analyze individual RDS Aurora cluster"""
        try:
            cluster_id = db_cluster['DBClusterIdentifier']
            
            # Get cluster members
            cluster_members = db_cluster.get('DBClusterMembers', [])
            
            # Get CloudWatch metrics for cluster
            cpu_utilization = self._get_average_metric(
                cloudwatch, 'AWS/RDS', 'CPUUtilization',
                [{'Name': 'DBClusterIdentifier', 'Value': cluster_id}]
            )
            
            database_connections = self._get_average_metric(
                cloudwatch, 'AWS/RDS', 'DatabaseConnections',
                [{'Name': 'DBClusterIdentifier', 'Value': cluster_id}]
            )
            
            # Analyze cluster members
            members_analysis = []
            for member in cluster_members:
                member_id = member.get('DBInstanceIdentifier')
                if member_id:
                    try:
                        member_response = rds_client.describe_db_instances(DBInstanceIdentifier=member_id)
                        if member_response.get('DBInstances'):
                            member_instance = member_response['DBInstances'][0]
                            member_analysis = self._analyze_instance(rds_client, cloudwatch, member_instance, region)
                            members_analysis.append(member_analysis)
                    except Exception as e:
                        self.logger.warning(f"Could not analyze cluster member {member_id}: {str(e)}")
            
            # Generate cluster-level recommendations
            recommendations = []
            if len(cluster_members) > 2 and cpu_utilization < 20:
                recommendations.append("Consider reducing number of cluster instances due to low utilization")
            
            if cpu_utilization < 10:
                recommendations.append("Very low cluster CPU utilization - consider Aurora Serverless")
            
            reader_count = sum(1 for member in cluster_members if not member.get('IsClusterWriter', False))
            if reader_count > 1 and database_connections < 50:
                recommendations.append("Multiple read replicas with low connection count - consider reducing replicas")
            
            return {
                'db_cluster_identifier': cluster_id,
                'region': region,
                'engine': db_cluster.get('Engine'),
                'engine_version': db_cluster.get('EngineVersion'),
                'status': db_cluster.get('Status'),
                'multi_az': db_cluster.get('MultiAZ', False),
                'backup_retention_period': db_cluster.get('BackupRetentionPeriod'),
                'cluster_members_count': len(cluster_members),
                'writer_instances': sum(1 for member in cluster_members if member.get('IsClusterWriter', False)),
                'reader_instances': sum(1 for member in cluster_members if not member.get('IsClusterWriter', False)),
                'cpu_utilization': round(cpu_utilization, 2),
                'database_connections': round(database_connections, 2),
                'cluster_members': members_analysis,
                'recommendations': recommendations,
                'cost_optimization_potential': self._assess_cluster_optimization_potential(
                    cpu_utilization, database_connections, len(cluster_members)
                )
            }
            
        except Exception as e:
            self.logger.error(f"Error analyzing RDS cluster: {str(e)}")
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
    
    def _assess_instance_optimization_potential(self, cpu_util: float, connections: float, read_iops: float, write_iops: float) -> str:
        """Assess the cost optimization potential for RDS instance"""
        if cpu_util < 10 or (connections < 5 and read_iops < 10 and write_iops < 10):
            return 'High'
        elif cpu_util < 30 or connections < 20:
            return 'Medium'
        else:
            return 'Low'
    
    def _assess_cluster_optimization_potential(self, cpu_util: float, connections: float, member_count: int) -> str:
        """Assess the cost optimization potential for RDS cluster"""
        if cpu_util < 10 or (connections < 20 and member_count > 2):
            return 'High'
        elif cpu_util < 30 or (connections < 50 and member_count > 1):
            return 'Medium'
        else:
            return 'Low'
