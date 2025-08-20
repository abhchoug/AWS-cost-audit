from typing import Dict, List
import logging
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed

class LambdaAnalyzer:
    def __init__(self, aws_session):
        """Initialize Lambda analyzer with AWS session"""
        self.aws_session = aws_session
        self.logger = logging.getLogger(__name__)
        
    def analyze_resources(self, region: str = None) -> List[Dict]:
        """Main entry point for Lambda analysis - wrapper for analyze_functions"""
        return self.analyze_functions(region)
        
    def analyze_functions(self, region: str = None) -> List[Dict]:
        """Analyze Lambda functions for cost optimization opportunities"""
        functions_analysis = []
        
        try:
            regions = [region] if region else self.aws_session.get_available_regions('lambda')
            
            with ThreadPoolExecutor(max_workers=10) as executor:
                future_to_region = {
                    executor.submit(self._analyze_region_functions, reg): reg 
                    for reg in regions
                }
                
                for future in as_completed(future_to_region):
                    reg = future_to_region[future]
                    try:
                        region_functions = future.result()
                        functions_analysis.extend(region_functions)
                    except Exception as e:
                        self.logger.warning(f"Could not analyze Lambda in region {reg}: {str(e)}")
                        
        except Exception as e:
            self.logger.error(f"Error analyzing Lambda functions: {str(e)}")
        
        return functions_analysis
    
    def _analyze_region_functions(self, region: str) -> List[Dict]:
        """Analyze Lambda functions in a specific region"""
        region_functions = []
        
        try:
            lambda_client = self.aws_session.get_client('lambda', region)
            cloudwatch = self.aws_session.get_client('cloudwatch', region)
            
            # List all Lambda functions with pagination
            paginator = lambda_client.get_paginator('list_functions')
            
            for page in paginator.paginate():
                for function in page.get('Functions', []):
                    function_info = self._analyze_function(
                        lambda_client, cloudwatch, function, region
                    )
                    if function_info:
                        region_functions.append(function_info)
                        
        except Exception as e:
            self.logger.warning(f"Error analyzing Lambda functions in region {region}: {str(e)}")
        
        return region_functions
    
    def _analyze_function(self, lambda_client, cloudwatch, function: Dict, region: str) -> Dict:
        """Analyze individual Lambda function"""
        try:
            function_name = function['FunctionName']
            
            # Get CloudWatch metrics
            end_time = datetime.utcnow()
            start_time = end_time - timedelta(days=7)
            
            metrics = self._get_function_metrics(cloudwatch, function_name, start_time, end_time)
            
            # Analyze function configuration
            memory_size = function.get('MemorySize', 128)
            timeout = function.get('Timeout', 3)
            runtime = function.get('Runtime', 'unknown')
            code_size = function.get('CodeSize', 0)
            
            # Generate recommendations
            recommendations = self._generate_recommendations(metrics, memory_size, timeout, code_size)
            
            # Determine optimization potential
            optimization_potential = self._assess_optimization_potential(recommendations)
            
            return {
                'function_name': function_name,
                'region': region,
                'runtime': runtime,
                'memory_size_mb': memory_size,
                'timeout_seconds': timeout,
                'code_size_bytes': code_size,
                'invocations': metrics.get('invocations', 0),
                'errors': metrics.get('errors', 0),
                'duration_avg_ms': metrics.get('duration_avg', 0),
                'memory_utilized_avg_mb': metrics.get('memory_utilized', 0),
                'memory_utilization_pct': (metrics.get('memory_utilized', 0) / memory_size * 100) if memory_size > 0 else 0,
                'cold_starts': metrics.get('cold_starts', 0),
                'recommendations': recommendations,
                'cost_optimization_potential': optimization_potential,
                'estimated_monthly_invocations': metrics.get('invocations', 0) * 4.3,  # Weekly to monthly
                'last_modified': function.get('LastModified', ''),
            }
            
        except Exception as e:
            self.logger.warning(f"Error analyzing Lambda function {function.get('FunctionName', 'unknown')}: {str(e)}")
            return None
    
    def _get_function_metrics(self, cloudwatch, function_name: str, start_time: datetime, end_time: datetime) -> Dict:
        """Get CloudWatch metrics for Lambda function"""
        metrics = {}
        
        try:
            # Invocations
            invocations_response = cloudwatch.get_metric_statistics(
                Namespace='AWS/Lambda',
                MetricName='Invocations',
                Dimensions=[
                    {'Name': 'FunctionName', 'Value': function_name}
                ],
                StartTime=start_time,
                EndTime=end_time,
                Period=3600,  # 1 hour periods
                Statistics=['Sum']
            )
            
            metrics['invocations'] = sum([
                point['Sum'] for point in invocations_response.get('Datapoints', [])
            ])
            
            # Errors
            errors_response = cloudwatch.get_metric_statistics(
                Namespace='AWS/Lambda',
                MetricName='Errors',
                Dimensions=[
                    {'Name': 'FunctionName', 'Value': function_name}
                ],
                StartTime=start_time,
                EndTime=end_time,
                Period=3600,
                Statistics=['Sum']
            )
            
            metrics['errors'] = sum([
                point['Sum'] for point in errors_response.get('Datapoints', [])
            ])
            
            # Duration
            duration_response = cloudwatch.get_metric_statistics(
                Namespace='AWS/Lambda',
                MetricName='Duration',
                Dimensions=[
                    {'Name': 'FunctionName', 'Value': function_name}
                ],
                StartTime=start_time,
                EndTime=end_time,
                Period=3600,
                Statistics=['Average']
            )
            
            duration_points = duration_response.get('Datapoints', [])
            metrics['duration_avg'] = sum([point['Average'] for point in duration_points]) / len(duration_points) if duration_points else 0
            
            # Memory utilization (if available)
            try:
                memory_response = cloudwatch.get_metric_statistics(
                    Namespace='AWS/Lambda',
                    MetricName='MemoryUtilization',
                    Dimensions=[
                        {'Name': 'FunctionName', 'Value': function_name}
                    ],
                    StartTime=start_time,
                    EndTime=end_time,
                    Period=3600,
                    Statistics=['Average']
                )
                
                memory_points = memory_response.get('Datapoints', [])
                metrics['memory_utilized'] = sum([point['Average'] for point in memory_points]) / len(memory_points) if memory_points else 0
            except:
                # Memory utilization metric may not be available for all functions
                metrics['memory_utilized'] = 0
                
        except Exception as e:
            self.logger.warning(f"Error getting metrics for function {function_name}: {str(e)}")
        
        return metrics
    
    def _generate_recommendations(self, metrics: Dict, memory_size: int, timeout: int, code_size: int) -> List[str]:
        """Generate optimization recommendations for Lambda function"""
        recommendations = []
        
        # Memory optimization
        memory_utilization = (metrics.get('memory_utilized', 0) / memory_size * 100) if memory_size > 0 else 0
        if memory_utilization > 0 and memory_utilization < 60:
            recommendations.append(f"Memory over-allocated - only using {memory_utilization:.1f}% of {memory_size}MB")
        elif memory_utilization > 85:
            recommendations.append(f"Memory under-allocated - using {memory_utilization:.1f}% of {memory_size}MB, consider increasing")
        
        # Timeout optimization
        avg_duration = metrics.get('duration_avg', 0)
        if avg_duration > 0 and timeout > avg_duration * 3:
            recommendations.append(f"Timeout too high - avg duration {avg_duration:.0f}ms but timeout is {timeout}s")
        
        # Error rate analysis
        invocations = metrics.get('invocations', 0)
        errors = metrics.get('errors', 0)
        if invocations > 0:
            error_rate = (errors / invocations) * 100
            if error_rate > 5:
                recommendations.append(f"High error rate: {error_rate:.1f}% - investigate function reliability")
        
        # Cold start analysis
        if invocations > 0 and invocations < 100:  # Low usage
            recommendations.append("Low usage function - consider consolidating or using provisioned concurrency")
        
        # Code size optimization
        if code_size > 50 * 1024 * 1024:  # 50MB
            recommendations.append("Large code size - consider code optimization or using layers")
        
        # No invocations
        if invocations == 0:
            recommendations.append("Function has no invocations - consider deleting if unused")
        
        return recommendations
    
    def _assess_optimization_potential(self, recommendations: List[str]) -> str:
        """Assess cost optimization potential based on recommendations"""
        if not recommendations:
            return "Low"
        
        high_impact_keywords = ['no invocations', 'over-allocated', 'consolidating', 'deleting']
        medium_impact_keywords = ['timeout too high', 'error rate', 'code optimization']
        
        for rec in recommendations:
            if any(keyword in rec.lower() for keyword in high_impact_keywords):
                return "High"
        
        for rec in recommendations:
            if any(keyword in rec.lower() for keyword in medium_impact_keywords):
                return "Medium"
        
        return "Low"
