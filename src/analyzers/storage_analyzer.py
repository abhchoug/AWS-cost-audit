from typing import Dict, List
import logging
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed

class StorageAnalyzer:
    def __init__(self, aws_session):
        """Initialize Storage analyzer with AWS session"""
        self.aws_session = aws_session
        self.logger = logging.getLogger(__name__)
        
    def analyze_resources(self, region: str = None) -> List[Dict]:
        """Analyze all storage resources for cost optimization opportunities"""
        all_resources = []
        
        try:
            # Analyze S3 buckets
            s3_buckets = self.analyze_s3_buckets(region)
            all_resources.extend(s3_buckets)
            
            # Analyze EFS filesystems
            efs_filesystems = self.analyze_efs_filesystems(region)
            all_resources.extend(efs_filesystems)
            
        except Exception as e:
            self.logger.error(f"Error in storage resources analysis: {str(e)}")
        
        return all_resources

    def analyze_s3_buckets(self, region: str = None) -> List[Dict]:
        """Analyze S3 buckets for cost optimization opportunities"""
        buckets_analysis = []
        
        try:
            s3_client = self.aws_session.get_client('s3')
            cloudwatch = self.aws_session.get_client('cloudwatch')
            
            # Get all buckets
            buckets_response = s3_client.list_buckets()
            buckets = buckets_response.get('Buckets', [])
            
            # Analyze buckets in parallel
            with ThreadPoolExecutor(max_workers=10) as executor:
                future_to_bucket = {
                    executor.submit(self._analyze_s3_bucket, s3_client, cloudwatch, bucket): bucket['Name'] 
                    for bucket in buckets
                }
                
                for future in as_completed(future_to_bucket):
                    bucket_name = future_to_bucket[future]
                    try:
                        bucket_info = future.result()
                        if bucket_info:
                            buckets_analysis.append(bucket_info)
                    except Exception as e:
                        self.logger.warning(f"Could not analyze S3 bucket {bucket_name}: {str(e)}")
                        
        except Exception as e:
            self.logger.error(f"Error analyzing S3 buckets: {str(e)}")
        
        return buckets_analysis
    
    def _analyze_s3_bucket(self, s3_client, cloudwatch, bucket: Dict) -> Dict:
        """Analyze individual S3 bucket"""
        try:
            bucket_name = bucket['Name']
            creation_date = bucket.get('CreationDate')
            
            # Get bucket region
            try:
                location_response = s3_client.get_bucket_location(Bucket=bucket_name)
                bucket_region = location_response.get('LocationConstraint') or 'us-east-1'
            except:
                bucket_region = 'unknown'
            
            # Get bucket size and object count from CloudWatch
            end_time = datetime.utcnow()
            start_time = end_time - timedelta(days=1)
            
            bucket_size_bytes = 0
            object_count = 0
            
            try:
                # Get bucket size
                size_response = cloudwatch.get_metric_statistics(
                    Namespace='AWS/S3',
                    MetricName='BucketSizeBytes',
                    Dimensions=[
                        {'Name': 'BucketName', 'Value': bucket_name},
                        {'Name': 'StorageType', 'Value': 'StandardStorage'}
                    ],
                    StartTime=start_time,
                    EndTime=end_time,
                    Period=86400,  # Daily
                    Statistics=['Average']
                )
                
                if size_response.get('Datapoints'):
                    bucket_size_bytes = size_response['Datapoints'][-1]['Average']
                
                # Get object count
                count_response = cloudwatch.get_metric_statistics(
                    Namespace='AWS/S3',
                    MetricName='NumberOfObjects',
                    Dimensions=[
                        {'Name': 'BucketName', 'Value': bucket_name},
                        {'Name': 'StorageType', 'Value': 'AllStorageTypes'}
                    ],
                    StartTime=start_time,
                    EndTime=end_time,
                    Period=86400,
                    Statistics=['Average']
                )
                
                if count_response.get('Datapoints'):
                    object_count = int(count_response['Datapoints'][-1]['Average'])
                    
            except Exception as e:
                self.logger.warning(f"Could not get CloudWatch metrics for bucket {bucket_name}: {str(e)}")
            
            # Get bucket configuration details
            versioning_enabled = False
            lifecycle_configured = False
            replication_configured = False
            logging_enabled = False
            
            try:
                # Check versioning
                versioning_response = s3_client.get_bucket_versioning(Bucket=bucket_name)
                versioning_enabled = versioning_response.get('Status') == 'Enabled'
            except:
                pass
            
            try:
                # Check lifecycle
                s3_client.get_bucket_lifecycle_configuration(Bucket=bucket_name)
                lifecycle_configured = True
            except s3_client.exceptions.NoSuchLifecycleConfiguration:
                lifecycle_configured = False
            except:
                pass
            
            try:
                # Check replication
                s3_client.get_bucket_replication(Bucket=bucket_name)
                replication_configured = True
            except s3_client.exceptions.NoSuchReplication:
                replication_configured = False
            except:
                pass
            
            try:
                # Check access logging
                logging_response = s3_client.get_bucket_logging(Bucket=bucket_name)
                logging_enabled = 'LoggingEnabled' in logging_response
            except:
                pass
            
            # Calculate age
            age_days = 0
            if creation_date:
                age_days = (datetime.now(creation_date.tzinfo) - creation_date).days
            
            # Generate recommendations
            recommendations = self._generate_s3_bucket_recommendations(
                bucket_size_bytes, object_count, versioning_enabled, lifecycle_configured, 
                replication_configured, age_days, bucket_name
            )
            
            # Determine optimization potential
            optimization_potential = self._assess_s3_bucket_optimization_potential(recommendations, bucket_size_bytes)
            
            # Estimate monthly cost (S3 Standard: ~$0.023 per GB)
            bucket_size_gb = bucket_size_bytes / (1024**3) if bucket_size_bytes > 0 else 0
            estimated_monthly_storage_cost = bucket_size_gb * 0.023
            
            return {
                'bucket_name': bucket_name,
                'region': bucket_region,
                'size_bytes': bucket_size_bytes,
                'size_gb': bucket_size_gb,
                'object_count': object_count,
                'age_days': age_days,
                'creation_date': creation_date.isoformat() if creation_date else None,
                'versioning_enabled': versioning_enabled,
                'lifecycle_configured': lifecycle_configured,
                'replication_configured': replication_configured,
                'logging_enabled': logging_enabled,
                'estimated_monthly_storage_cost': estimated_monthly_storage_cost,
                'recommendations': recommendations,
                'cost_optimization_potential': optimization_potential
            }
            
        except Exception as e:
            self.logger.warning(f"Error analyzing S3 bucket {bucket.get('Name', 'unknown')}: {str(e)}")
            return None
    
    def _generate_s3_bucket_recommendations(self, size_bytes: int, object_count: int, 
                                           versioning_enabled: bool, lifecycle_configured: bool,
                                           replication_configured: bool, age_days: int, bucket_name: str) -> List[str]:
        """Generate optimization recommendations for S3 bucket"""
        recommendations = []
        
        size_gb = size_bytes / (1024**3) if size_bytes > 0 else 0
        
        # Size-based recommendations
        if size_gb == 0 and object_count == 0:
            recommendations.append("Empty bucket - consider deletion if not needed")
        elif size_gb > 1000:  # > 1TB
            recommendations.append(f"Large bucket ({size_gb:.1f} GB) - consider Intelligent Tiering or lifecycle policies")
        elif size_gb > 100:  # > 100GB
            recommendations.append(f"Significant storage ({size_gb:.1f} GB) - review if all data is needed")
        
        # Lifecycle recommendations
        if not lifecycle_configured and size_gb > 10:
            recommendations.append("No lifecycle policy configured - consider automatic tiering to IA/Glacier")
        
        # Versioning recommendations
        if versioning_enabled and not lifecycle_configured:
            recommendations.append("Versioning enabled without lifecycle policy - old versions may accumulate costs")
        
        # Age-based recommendations
        if age_days > 365 and size_gb > 50 and not lifecycle_configured:
            recommendations.append("Old bucket with significant data - consider archival storage classes")
        
        # Object count recommendations
        if object_count > 1000000:  # > 1M objects
            recommendations.append(f"High object count ({object_count:,}) - consider request cost optimization")
        
        # Replication cost awareness
        if replication_configured:
            recommendations.append("Cross-region replication enabled - verify if still needed (doubles storage cost)")
        
        return recommendations
    
    def _assess_s3_bucket_optimization_potential(self, recommendations: List[str], size_bytes: int) -> str:
        """Assess cost optimization potential for S3 bucket"""
        if not recommendations:
            return "Low"
        
        size_gb = size_bytes / (1024**3) if size_bytes > 0 else 0
        
        high_impact_keywords = ['empty bucket', 'deletion', 'replication', 'large bucket']
        medium_impact_keywords = ['lifecycle', 'archival', 'significant storage', 'versioning']
        
        # High impact for large buckets or critical issues
        if size_gb > 500:  # Large bucket
            for rec in recommendations:
                if any(keyword in rec.lower() for keyword in high_impact_keywords):
                    return "High"
        
        for rec in recommendations:
            if any(keyword in rec.lower() for keyword in high_impact_keywords):
                return "High"
        
        for rec in recommendations:
            if any(keyword in rec.lower() for keyword in medium_impact_keywords):
                return "Medium"
        
        return "Low"
    
    def analyze_efs_filesystems(self, region: str = None) -> List[Dict]:
        """Analyze EFS filesystems for cost optimization opportunities"""
        efs_analysis = []
        
        try:
            regions = [region] if region else self.aws_session.get_available_regions('efs')
            
            with ThreadPoolExecutor(max_workers=10) as executor:
                future_to_region = {
                    executor.submit(self._analyze_region_efs, reg): reg 
                    for reg in regions
                }
                
                for future in as_completed(future_to_region):
                    reg = future_to_region[future]
                    try:
                        region_efs = future.result()
                        efs_analysis.extend(region_efs)
                    except Exception as e:
                        self.logger.warning(f"Could not analyze EFS in region {reg}: {str(e)}")
                        
        except Exception as e:
            self.logger.error(f"Error analyzing EFS filesystems: {str(e)}")
        
        return efs_analysis
    
    def _analyze_region_efs(self, region: str) -> List[Dict]:
        """Analyze EFS filesystems in a specific region"""
        region_efs = []
        
        try:
            efs_client = self.aws_session.get_client('efs', region)
            
            # Get EFS filesystems
            filesystems_response = efs_client.describe_file_systems()
            
            for filesystem in filesystems_response.get('FileSystems', []):
                efs_info = self._analyze_efs_filesystem(efs_client, filesystem, region)
                if efs_info:
                    region_efs.append(efs_info)
                    
        except Exception as e:
            self.logger.warning(f"Error analyzing EFS in region {region}: {str(e)}")
        
        return region_efs
    
    def _analyze_efs_filesystem(self, efs_client, filesystem: Dict, region: str) -> Dict:
        """Analyze individual EFS filesystem"""
        try:
            file_system_id = filesystem['FileSystemId']
            creation_time = filesystem.get('CreationTime')
            size_bytes = filesystem.get('SizeInBytes', {}).get('Value', 0)
            performance_mode = filesystem.get('PerformanceMode', 'generalPurpose')
            throughput_mode = filesystem.get('ThroughputMode', 'bursting')
            lifecycle_policy = filesystem.get('LifecyclePolicyTransitionAge')
            
            # Get mount targets
            mount_targets_response = efs_client.describe_mount_targets(
                FileSystemId=file_system_id
            )
            mount_targets = mount_targets_response.get('MountTargets', [])
            
            # Calculate age
            age_days = 0
            if creation_time:
                age_days = (datetime.now(creation_time.tzinfo) - creation_time).days
            
            # Generate recommendations
            recommendations = self._generate_efs_recommendations(
                size_bytes, len(mount_targets), performance_mode, throughput_mode, 
                lifecycle_policy, age_days
            )
            
            # Determine optimization potential
            optimization_potential = self._assess_efs_optimization_potential(recommendations, size_bytes)
            
            # Estimate monthly cost (EFS: ~$0.30 per GB for Standard)
            size_gb = size_bytes / (1024**3) if size_bytes > 0 else 0
            estimated_monthly_cost = size_gb * 0.30
            
            return {
                'file_system_id': file_system_id,
                'region': region,
                'size_bytes': size_bytes,
                'size_gb': size_gb,
                'performance_mode': performance_mode,
                'throughput_mode': throughput_mode,
                'mount_targets_count': len(mount_targets),
                'lifecycle_policy': lifecycle_policy,
                'age_days': age_days,
                'creation_date': creation_time.isoformat() if creation_time else None,
                'estimated_monthly_cost': estimated_monthly_cost,
                'recommendations': recommendations,
                'cost_optimization_potential': optimization_potential
            }
            
        except Exception as e:
            self.logger.warning(f"Error analyzing EFS filesystem {filesystem.get('FileSystemId', 'unknown')}: {str(e)}")
            return None
    
    def _generate_efs_recommendations(self, size_bytes: int, mount_targets: int, 
                                     performance_mode: str, throughput_mode: str,
                                     lifecycle_policy: str, age_days: int) -> List[str]:
        """Generate optimization recommendations for EFS filesystem"""
        recommendations = []
        
        size_gb = size_bytes / (1024**3) if size_bytes > 0 else 0
        
        # Size-based recommendations
        if size_gb == 0:
            recommendations.append("Empty filesystem - consider deletion if not needed")
        elif size_gb > 100 and not lifecycle_policy:
            recommendations.append(f"Large filesystem ({size_gb:.1f} GB) without lifecycle policy - consider IA storage class")
        
        # Mount target recommendations
        if mount_targets == 0:
            recommendations.append("No mount targets - filesystem may be unused")
        
        # Performance mode recommendations
        if performance_mode == 'maxIO' and size_gb < 10:
            recommendations.append("Max I/O mode for small filesystem - consider General Purpose mode for cost savings")
        
        # Throughput mode recommendations
        if throughput_mode == 'provisioned':
            recommendations.append("Provisioned throughput mode - verify if sustained high throughput is needed")
        
        # Age-based recommendations
        if age_days > 90 and size_gb > 0 and not lifecycle_policy:
            recommendations.append("Older filesystem without lifecycle management - consider automatic IA transition")
        
        return recommendations
    
    def _assess_efs_optimization_potential(self, recommendations: List[str], size_bytes: int) -> str:
        """Assess cost optimization potential for EFS filesystem"""
        if not recommendations:
            return "Low"
        
        size_gb = size_bytes / (1024**3) if size_bytes > 0 else 0
        
        high_impact_keywords = ['empty', 'deletion', 'unused', 'no mount targets']
        medium_impact_keywords = ['lifecycle', 'provisioned', 'large filesystem']
        
        for rec in recommendations:
            if any(keyword in rec.lower() for keyword in high_impact_keywords):
                return "High"
        
        # Medium impact for large filesystems with optimization opportunities
        if size_gb > 50:
            for rec in recommendations:
                if any(keyword in rec.lower() for keyword in medium_impact_keywords):
                    return "Medium"
        
        for rec in recommendations:
            if any(keyword in rec.lower() for keyword in medium_impact_keywords):
                return "Medium"
        
        return "Low"
