from typing import Dict, List
import logging
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed

class EC2Analyzer:
    def __init__(self, aws_session):
        """Initialize EC2 analyzer with AWS session"""
        self.aws_session = aws_session
        self.logger = logging.getLogger(__name__)
        
    def analyze_instances(self, region: str = None) -> List[Dict]:
        """Analyze EC2 instances for cost optimization opportunities"""
        instances_analysis = []
        
        try:
            regions = [region] if region else self.aws_session.get_available_regions('ec2')
            
            # Use parallel processing for better performance
            with ThreadPoolExecutor(max_workers=10) as executor:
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
                        self.logger.warning(f"Could not analyze EC2 in region {reg}: {str(e)}")
        
        except Exception as e:
            self.logger.error(f"Error analyzing EC2 instances: {str(e)}")
        
        return instances_analysis
    
    def _analyze_region_instances(self, region: str) -> List[Dict]:
        """Analyze EC2 instances in a specific region"""
        region_instances = []
        
        try:
            ec2_client = self.aws_session.get_client('ec2', region)
            cloudwatch = self.aws_session.get_client('cloudwatch', region)
            
            # Get EC2 instances with pagination
            paginator = ec2_client.get_paginator('describe_instances')
            
            for page in paginator.paginate():
                for reservation in page.get('Reservations', []):
                    for instance in reservation.get('Instances', []):
                        instance_info = self._analyze_instance(ec2_client, cloudwatch, instance, region)
                        if instance_info:
                            region_instances.append(instance_info)
                            
        except Exception as e:
            self.logger.warning(f"Error analyzing EC2 instances in region {region}: {str(e)}")
        
        return region_instances
    
    def analyze_volumes(self, region: str = None) -> List[Dict]:
        """Analyze EBS volumes for cost optimization opportunities"""
        volumes_analysis = []
        
        try:
            regions = [region] if region else self.aws_session.get_available_regions('ec2')
            
            for reg in regions:
                try:
                    ec2_client = self.aws_session.get_client('ec2', reg)
                    cloudwatch = self.aws_session.get_client('cloudwatch', reg)
                    
                    # Get EBS volumes
                    volumes_response = ec2_client.describe_volumes()
                    
                    for volume in volumes_response.get('Volumes', []):
                        volume_info = self._analyze_volume(ec2_client, cloudwatch, volume, reg)
                        if volume_info:
                            volumes_analysis.append(volume_info)
                            
                except Exception as e:
                    self.logger.warning(f"Could not analyze EBS volumes in region {reg}: {str(e)}")
                    continue
        
        except Exception as e:
            self.logger.error(f"Error analyzing EBS volumes: {str(e)}")
        
        return volumes_analysis
    
    def _analyze_instance(self, ec2_client, cloudwatch, instance: Dict, region: str) -> Dict:
        """Analyze individual EC2 instance"""
        try:
            instance_id = instance['InstanceId']
            
            # Get CloudWatch metrics
            cpu_utilization = self._get_average_metric(
                cloudwatch, 'AWS/EC2', 'CPUUtilization',
                [{'Name': 'InstanceId', 'Value': instance_id}]
            )
            
            network_in = self._get_average_metric(
                cloudwatch, 'AWS/EC2', 'NetworkIn',
                [{'Name': 'InstanceId', 'Value': instance_id}]
            )
            
            network_out = self._get_average_metric(
                cloudwatch, 'AWS/EC2', 'NetworkOut',
                [{'Name': 'InstanceId', 'Value': instance_id}]
            )
            
            # Get instance uptime
            launch_time = instance.get('LaunchTime')
            uptime_days = 0
            if launch_time:
                from datetime import datetime
                uptime_days = (datetime.now(launch_time.tzinfo) - launch_time).days
            
            # Generate recommendations
            recommendations = []
            state = instance.get('State', {}).get('Name', 'unknown')
            
            if state == 'stopped':
                recommendations.append("Instance is stopped - consider terminating if no longer needed")
            elif state == 'running':
                if cpu_utilization < 5:
                    recommendations.append("Very low CPU utilization - instance may be idle")
                elif cpu_utilization < 15:
                    recommendations.append("Low CPU utilization - consider downsizing instance type")
                
                if network_in < 1000 and network_out < 1000:  # Less than 1KB/s average
                    recommendations.append("Very low network activity - instance may not be actively used")
                
                if uptime_days > 30 and cpu_utilization < 20:
                    recommendations.append("Long-running instance with low utilization - consider Spot instances or scheduled shutdown")
            
            # Check for old generation instance types
            instance_type = instance.get('InstanceType', '')
            if any(old_gen in instance_type for old_gen in ['t2.', 'm4.', 'c4.', 'r4.']):
                recommendations.append("Consider upgrading to newer generation instance types for better price/performance")
            
            return {
                'instance_id': instance_id,
                'region': region,
                'instance_type': instance_type,
                'state': state,
                'launch_time': launch_time.isoformat() if launch_time else None,
                'uptime_days': uptime_days,
                'platform': instance.get('Platform', 'Linux'),
                'vpc_id': instance.get('VpcId'),
                'subnet_id': instance.get('SubnetId'),
                'public_ip': instance.get('PublicIpAddress'),
                'private_ip': instance.get('PrivateIpAddress'),
                'cpu_utilization': round(cpu_utilization, 2),
                'network_in_bytes': round(network_in, 2),
                'network_out_bytes': round(network_out, 2),
                'recommendations': recommendations,
                'cost_optimization_potential': self._assess_instance_optimization_potential(
                    cpu_utilization, network_in, network_out, state, uptime_days
                )
            }
            
        except Exception as e:
            self.logger.error(f"Error analyzing EC2 instance: {str(e)}")
            return {}
    
    def _analyze_volume(self, ec2_client, cloudwatch, volume: Dict, region: str) -> Dict:
        """Analyze individual EBS volume"""
        try:
            volume_id = volume['VolumeId']
            
            # Get CloudWatch metrics
            volume_read_ops = self._get_average_metric(
                cloudwatch, 'AWS/EBS', 'VolumeReadOps',
                [{'Name': 'VolumeId', 'Value': volume_id}]
            )
            
            volume_write_ops = self._get_average_metric(
                cloudwatch, 'AWS/EBS', 'VolumeWriteOps',
                [{'Name': 'VolumeId', 'Value': volume_id}]
            )
            
            volume_read_bytes = self._get_average_metric(
                cloudwatch, 'AWS/EBS', 'VolumeReadBytes',
                [{'Name': 'VolumeId', 'Value': volume_id}]
            )
            
            volume_write_bytes = self._get_average_metric(
                cloudwatch, 'AWS/EBS', 'VolumeWriteBytes',
                [{'Name': 'VolumeId', 'Value': volume_id}]
            )
            
            # Generate recommendations
            recommendations = []
            state = volume.get('State', 'unknown')
            
            if state == 'available':
                recommendations.append("Volume is unattached - consider deleting if not needed")
            elif state == 'in-use':
                if volume_read_ops < 1 and volume_write_ops < 1:
                    recommendations.append("Very low I/O activity - volume may be underutilized")
                
                # Check for over-provisioned IOPS
                volume_type = volume.get('VolumeType', '')
                if volume_type in ['io1', 'io2'] and (volume_read_ops + volume_write_ops) < 100:
                    recommendations.append("Provisioned IOPS volume with low usage - consider gp3 for cost savings")
                
                # Check for old volume types
                if volume_type == 'gp2':
                    recommendations.append("Consider upgrading from gp2 to gp3 for better price/performance")
                elif volume_type == 'standard':
                    recommendations.append("Standard EBS volumes are legacy - consider upgrading to gp3")
            
            return {
                'volume_id': volume_id,
                'region': region,
                'size_gb': volume.get('Size', 0),
                'volume_type': volume.get('VolumeType', 'unknown'),
                'state': state,
                'encrypted': volume.get('Encrypted', False),
                'attached_instance': volume.get('Attachments', [{}])[0].get('InstanceId') if volume.get('Attachments') else None,
                'iops': volume.get('Iops', 0),
                'throughput': volume.get('Throughput', 0),
                'volume_read_ops': round(volume_read_ops, 2),
                'volume_write_ops': round(volume_write_ops, 2),
                'volume_read_bytes': round(volume_read_bytes, 2),
                'volume_write_bytes': round(volume_write_bytes, 2),
                'recommendations': recommendations,
                'cost_optimization_potential': self._assess_volume_optimization_potential(
                    volume_read_ops, volume_write_ops, state, volume.get('VolumeType', '')
                )
            }
            
        except Exception as e:
            self.logger.error(f"Error analyzing EBS volume: {str(e)}")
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
    
    def _assess_instance_optimization_potential(self, cpu_util: float, network_in: float, network_out: float, state: str, uptime_days: int) -> str:
        """Assess the cost optimization potential for EC2 instance"""
        if state == 'stopped' or (cpu_util < 5 and network_in < 1000 and network_out < 1000):
            return 'High'
        elif cpu_util < 20 or (uptime_days > 30 and cpu_util < 30):
            return 'Medium'
        else:
            return 'Low'
    
    def _assess_volume_optimization_potential(self, read_ops: float, write_ops: float, state: str, volume_type: str) -> str:
        """Assess the cost optimization potential for EBS volume"""
        if state == 'available' or (read_ops < 1 and write_ops < 1):
            return 'High'
        elif volume_type in ['gp2', 'standard'] or (volume_type in ['io1', 'io2'] and read_ops + write_ops < 100):
            return 'Medium'
        else:
            return 'Low'
