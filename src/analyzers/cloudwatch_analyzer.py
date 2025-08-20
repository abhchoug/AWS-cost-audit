from typing import Dict, List
import logging
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed

class CloudWatchAnalyzer:
    def __init__(self, aws_session):
        """Initialize CloudWatch analyzer with AWS session"""
        self.aws_session = aws_session
        self.logger = logging.getLogger(__name__)
        
    def analyze_resources(self, region: str = None) -> List[Dict]:
        """Analyze all CloudWatch resources for cost optimization opportunities"""
        all_resources = []
        
        try:
            # Analyze log groups
            log_groups = self.analyze_log_groups(region)
            all_resources.extend(log_groups)
            
            # Analyze custom metrics
            custom_metrics = self.analyze_custom_metrics(region)
            all_resources.extend(custom_metrics)
            
        except Exception as e:
            self.logger.error(f"Error in CloudWatch resources analysis: {str(e)}")
        
        return all_resources

    def analyze_log_groups(self, region: str = None) -> List[Dict]:
        """Analyze CloudWatch Log Groups for cost optimization opportunities"""
        log_groups_analysis = []
        
        try:
            regions = [region] if region else self.aws_session.get_available_regions('logs')
            
            with ThreadPoolExecutor(max_workers=10) as executor:
                future_to_region = {
                    executor.submit(self._analyze_region_log_groups, reg): reg 
                    for reg in regions
                }
                
                for future in as_completed(future_to_region):
                    reg = future_to_region[future]
                    try:
                        region_log_groups = future.result()
                        log_groups_analysis.extend(region_log_groups)
                    except Exception as e:
                        self.logger.warning(f"Could not analyze CloudWatch Logs in region {reg}: {str(e)}")
                        
        except Exception as e:
            self.logger.error(f"Error analyzing CloudWatch Log Groups: {str(e)}")
        
        return log_groups_analysis
    
    def _analyze_region_log_groups(self, region: str) -> List[Dict]:
        """Analyze CloudWatch Log Groups in a specific region"""
        region_log_groups = []
        
        try:
            logs_client = self.aws_session.get_client('logs', region)
            
            # List all log groups with pagination
            paginator = logs_client.get_paginator('describe_log_groups')
            
            for page in paginator.paginate():
                for log_group in page.get('logGroups', []):
                    log_group_info = self._analyze_log_group(logs_client, log_group, region)
                    if log_group_info:
                        region_log_groups.append(log_group_info)
                        
        except Exception as e:
            self.logger.warning(f"Error analyzing CloudWatch Log Groups in region {region}: {str(e)}")
        
        return region_log_groups
    
    def _analyze_log_group(self, logs_client, log_group: Dict, region: str) -> Dict:
        """Analyze individual CloudWatch Log Group"""
        try:
            log_group_name = log_group['logGroupName']
            
            # Get log group details
            stored_bytes = log_group.get('storedBytes', 0)
            retention_days = log_group.get('retentionInDays', None)
            creation_time = log_group.get('creationTime', 0)
            
            # Convert creation time
            creation_date = datetime.fromtimestamp(creation_time / 1000) if creation_time > 0 else None
            age_days = (datetime.now() - creation_date).days if creation_date else 0
            
            # Get recent activity
            try:
                # Check for recent log streams
                streams_response = logs_client.describe_log_streams(
                    logGroupName=log_group_name,
                    orderBy='LastEventTime',
                    descending=True,
                    limit=1
                )
                
                last_event_time = 0
                if streams_response.get('logStreams'):
                    last_event_time = streams_response['logStreams'][0].get('lastEventTime', 0)
                
                last_activity = datetime.fromtimestamp(last_event_time / 1000) if last_event_time > 0 else None
                days_since_activity = (datetime.now() - last_activity).days if last_activity else age_days
                
            except Exception:
                days_since_activity = age_days
                last_activity = None
            
            # Generate recommendations
            recommendations = self._generate_log_group_recommendations(
                stored_bytes, retention_days, days_since_activity, age_days
            )
            
            # Determine optimization potential
            optimization_potential = self._assess_log_group_optimization_potential(recommendations)
            
            # Estimate monthly cost (CloudWatch Logs pricing: ~$0.50 per GB ingested, $0.03 per GB stored)
            stored_gb = stored_bytes / (1024**3) if stored_bytes > 0 else 0
            estimated_monthly_storage_cost = stored_gb * 0.03
            
            return {
                'log_group_name': log_group_name,
                'region': region,
                'stored_bytes': stored_bytes,
                'stored_gb': stored_gb,
                'retention_days': retention_days,
                'age_days': age_days,
                'days_since_last_activity': days_since_activity,
                'last_activity': last_activity.isoformat() if last_activity else None,
                'creation_date': creation_date.isoformat() if creation_date else None,
                'estimated_monthly_storage_cost': estimated_monthly_storage_cost,
                'recommendations': recommendations,
                'cost_optimization_potential': optimization_potential
            }
            
        except Exception as e:
            self.logger.warning(f"Error analyzing log group {log_group.get('logGroupName', 'unknown')}: {str(e)}")
            return None
    
    def _generate_log_group_recommendations(self, stored_bytes: int, retention_days: int, 
                                           days_since_activity: int, age_days: int) -> List[str]:
        """Generate optimization recommendations for CloudWatch Log Group"""
        recommendations = []
        
        # Storage size analysis
        stored_gb = stored_bytes / (1024**3) if stored_bytes > 0 else 0
        if stored_gb > 100:
            recommendations.append(f"Large log group ({stored_gb:.2f} GB) - consider log filtering or archival")
        
        # Retention policy analysis
        if retention_days is None:
            recommendations.append("No retention policy set - logs retained indefinitely, consider setting retention")
        elif retention_days > 365 and stored_gb > 10:
            recommendations.append(f"Long retention period ({retention_days} days) with significant storage - consider reducing")
        
        # Activity analysis
        if days_since_activity > 90:
            recommendations.append(f"No activity for {days_since_activity} days - log group may be unused")
        elif days_since_activity > 30 and stored_gb > 5:
            recommendations.append(f"No recent activity ({days_since_activity} days) with significant storage")
        
        # Age vs activity analysis
        if age_days > 180 and days_since_activity > 60:
            recommendations.append("Old log group with no recent activity - consider deletion")
        
        # Cost optimization suggestions
        if stored_gb > 50 and retention_days and retention_days > 90:
            recommendations.append("Consider using S3 archival for long-term log retention to reduce costs")
        
        return recommendations
    
    def _assess_log_group_optimization_potential(self, recommendations: List[str]) -> str:
        """Assess cost optimization potential for log group"""
        if not recommendations:
            return "Low"
        
        high_impact_keywords = ['unused', 'deletion', 'indefinitely', 'no activity']
        medium_impact_keywords = ['large log group', 'long retention', 'no recent activity', 'archival']
        
        for rec in recommendations:
            if any(keyword in rec.lower() for keyword in high_impact_keywords):
                return "High"
        
        for rec in recommendations:
            if any(keyword in rec.lower() for keyword in medium_impact_keywords):
                return "Medium"
        
        return "Low"
    
    def analyze_custom_metrics(self, region: str = None) -> List[Dict]:
        """Analyze custom CloudWatch metrics for cost optimization"""
        metrics_analysis = []
        
        try:
            regions = [region] if region else self.aws_session.get_available_regions('cloudwatch')
            
            for reg in regions:
                try:
                    cloudwatch = self.aws_session.get_client('cloudwatch', reg)
                    
                    # Get custom namespaces (non-AWS namespaces)
                    paginator = cloudwatch.get_paginator('list_metrics')
                    
                    namespace_metrics = {}
                    for page in paginator.paginate():
                        for metric in page.get('Metrics', []):
                            namespace = metric.get('Namespace', '')
                            if not namespace.startswith('AWS/'):  # Custom metrics
                                if namespace not in namespace_metrics:
                                    namespace_metrics[namespace] = 0
                                namespace_metrics[namespace] += 1
                    
                    # Analyze each custom namespace
                    for namespace, metric_count in namespace_metrics.items():
                        if metric_count > 0:
                            metrics_analysis.append({
                                'namespace': namespace,
                                'region': reg,
                                'metric_count': metric_count,
                                'estimated_monthly_cost': metric_count * 0.30,  # $0.30 per metric per month
                                'recommendations': self._generate_custom_metrics_recommendations(metric_count),
                                'cost_optimization_potential': 'High' if metric_count > 100 else 'Medium' if metric_count > 20 else 'Low'
                            })
                            
                except Exception as e:
                    self.logger.warning(f"Could not analyze custom metrics in region {reg}: {str(e)}")
                    
        except Exception as e:
            self.logger.error(f"Error analyzing custom CloudWatch metrics: {str(e)}")
        
        return metrics_analysis
    
    def _generate_custom_metrics_recommendations(self, metric_count: int) -> List[str]:
        """Generate recommendations for custom metrics"""
        recommendations = []
        
        if metric_count > 100:
            recommendations.append(f"High number of custom metrics ({metric_count}) - review necessity of all metrics")
        elif metric_count > 50:
            recommendations.append(f"Moderate number of custom metrics ({metric_count}) - consider metric consolidation")
        
        if metric_count > 20:
            recommendations.append("Consider using metric filters on log groups instead of custom metrics where possible")
            recommendations.append("Review metric retention and consider shorter periods for non-critical metrics")
        
        return recommendations
