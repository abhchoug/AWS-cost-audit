#!/usr/bin/env python3

import os
import sys
import argparse
import logging
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import time

# Add the src directory to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from aws_session import AWSSession
from cost_analyzer import CostAnalyzer
from analyzers.ec2_analyzer import EC2Analyzer
from analyzers.rds_analyzer import RDSAnalyzer
from analyzers.eks_analyzer import EKSAnalyzer
from analyzers.ecs_analyzer import ECSAnalyzer
from analyzers.lambda_analyzer import LambdaAnalyzer
from analyzers.cloudwatch_analyzer import CloudWatchAnalyzer
from analyzers.networking_analyzer import NetworkingAnalyzer
from analyzers.storage_analyzer import StorageAnalyzer
from report_generator import ReportGenerator

class AWSCostOptimizer:
    def __init__(self):
        """Initialize AWS Cost Optimizer"""
        self.logger = logging.getLogger(__name__)
        
        # Initialize AWS session
        try:
            self.aws_session = AWSSession()
            self.logger.info("AWS session initialized successfully")
        except Exception as e:
            self.logger.error(f"Failed to initialize AWS session: {str(e)}")
            raise
        
        # Initialize analyzers
        self.cost_analyzer = CostAnalyzer(self.aws_session)
        self.ec2_analyzer = EC2Analyzer(self.aws_session)
        self.rds_analyzer = RDSAnalyzer(self.aws_session)
        self.eks_analyzer = EKSAnalyzer(self.aws_session)
        self.ecs_analyzer = ECSAnalyzer(self.aws_session)
        self.lambda_analyzer = LambdaAnalyzer(self.aws_session)
        self.cloudwatch_analyzer = CloudWatchAnalyzer(self.aws_session)
        self.networking_analyzer = NetworkingAnalyzer(self.aws_session)
        self.storage_analyzer = StorageAnalyzer(self.aws_session)
        
        # Initialize report generator
        self.report_generator = ReportGenerator()
    
    def run_analysis(self, analysis_period_days: int = 30, region: str = None) -> dict:
        """Run comprehensive AWS cost analysis with parallel processing"""
        self.logger.info("Starting AWS cost optimization analysis...")
        start_time = time.time()
        
        analysis_data = {
            'analysis_period_days': analysis_period_days,
            'analysis_timestamp': datetime.now().isoformat(),
            'regions_analyzed': [],
        }

        try:
            # Cost and usage analysis (run first as others might depend on it)
            self.logger.info("Analyzing cost and usage data...")
            cost_data = self.cost_analyzer.get_cost_and_usage(analysis_period_days)
            services_cost = self.cost_analyzer.analyze_service_costs(cost_data)
            
            # Get recommendations
            rightsizing_recommendations = self.cost_analyzer.get_rightsizing_recommendations()
            reservation_recommendations = self.cost_analyzer.get_reservation_recommendations()
            savings_plans_recommendations = self.cost_analyzer.get_savings_plans_recommendations()
            
            analysis_data['cost_analysis'] = {
                'services_cost': services_cost,
                'rightsizing_recommendations': rightsizing_recommendations,
                'reservation_recommendations': reservation_recommendations,
                'savings_plans_recommendations': savings_plans_recommendations
            }
            
            # Define service analysis tasks for parallel execution
            service_analysis_tasks = [
                ('ec2', self.ec2_analyzer, ['analyze_instances', 'analyze_volumes']),
                ('rds', self.rds_analyzer, ['analyze_instances', 'analyze_clusters']),
                ('eks', self.eks_analyzer, ['analyze_clusters']),
                ('ecs', self.ecs_analyzer, ['analyze_clusters']),
                ('lambda', self.lambda_analyzer, ['analyze_functions']),
                ('cloudwatch', self.cloudwatch_analyzer, ['analyze_resources']),
                ('networking', self.networking_analyzer, ['analyze_resources']),
                ('storage', self.storage_analyzer, ['analyze_resources'])
            ]
            
            # Execute service analysis tasks in parallel
            with ThreadPoolExecutor(max_workers=6) as executor:
                future_to_service = {}
                
                for service_name, analyzer, methods in service_analysis_tasks:
                    for method_name in methods:
                        if hasattr(analyzer, method_name):
                            method = getattr(analyzer, method_name)
                            future = executor.submit(method, region)
                            future_to_service[future] = (service_name, method_name)
                
                service_results = {}
                for future in as_completed(future_to_service):
                    service_name, method_name = future_to_service[future]
                    try:
                        result = future.result(timeout=300)  # 5 minute timeout per task
                        if service_name not in service_results:
                            service_results[service_name] = {}
                        
                        # Map method names to result keys
                        if method_name == 'analyze_instances':
                            key = 'instances'
                        elif method_name == 'analyze_volumes':
                            key = 'volumes'
                        elif method_name == 'analyze_clusters':
                            key = 'clusters'
                        elif method_name == 'analyze_functions':
                            key = 'functions'
                        else:
                            key = 'resources'
                            
                        service_results[service_name][key] = result
                        self.logger.info(f"Completed {service_name} {method_name} analysis")
                        
                    except Exception as e:
                        self.logger.error(f"Failed {service_name} {method_name} analysis: {str(e)}")
                        if service_name not in service_results:
                            service_results[service_name] = {}
                        service_results[service_name][method_name] = []
            
            # Add service results to analysis data
            for service_name, results in service_results.items():
                analysis_data[f'{service_name}_analysis'] = results
            
            # Collect regions analyzed
            regions_analyzed = set()
            for service_name, service_data in service_results.items():
                for result_type, items in service_data.items():
                    for item in items if isinstance(items, list) else []:
                        if isinstance(item, dict) and 'region' in item:
                            regions_analyzed.add(item['region'])

            analysis_data['regions_analyzed'] = sorted(list(regions_analyzed))
            
            # Calculate execution time
            execution_time = time.time() - start_time
            analysis_data['execution_time_seconds'] = round(execution_time, 2)
            
            self.logger.info(f"Analysis completed successfully in {execution_time:.2f} seconds. Analyzed {len(regions_analyzed)} regions.")
            return analysis_data
            
        except Exception as e:
            self.logger.error(f"Error during analysis: {str(e)}")
            raise
    
    def generate_reports(self, analysis_data: dict) -> dict:
        """Generate HTML and JSON reports"""
        self.logger.info("Generating reports...")
        
        try:
            html_report_path = self.report_generator.generate_html_report(analysis_data)
            json_report_path = self.report_generator.generate_json_report(analysis_data)
            
            return {
                'html_report': html_report_path,
                'json_report': json_report_path
            }
            
        except Exception as e:
            self.logger.error(f"Error generating reports: {str(e)}")
            raise

def setup_logging(verbose: bool = False):
    """Set up logging configuration"""
    log_level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler('aws_cost_optimizer.log')
        ]
    )

def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='AWS Cost Optimization Analyzer')
    parser.add_argument('--days', type=int, default=30, 
                       help='Number of days for analysis (default: 30)')
    parser.add_argument('--region', type=str, default='us-gov-east-1',
                       help='AWS region to analyze (default: us-gov-east-1)')
    parser.add_argument('--output-dir', type=str, default='reports',
                       help='Output directory for reports (default: reports)')
    parser.add_argument('--verbose', '-v', action='store_true',
                       help='Enable verbose logging')
    
    args = parser.parse_args()
    
    # Set up logging
    setup_logging(args.verbose)
    logger = logging.getLogger(__name__)
    
    try:
        # Create output directory
        os.makedirs(args.output_dir, exist_ok=True)
        
        # Initialize and run analyzer
        optimizer = AWSCostOptimizer()
        optimizer.report_generator.output_dir = args.output_dir
        
        # Run analysis
        analysis_data = optimizer.run_analysis(args.days, args.region)
        
        # Generate reports
        report_paths = optimizer.generate_reports(analysis_data)
        
        # Print results
        print(f"\n{'='*60}")
        print("AWS Cost Optimization Analysis Complete!")
        print(f"{'='*60}")
        print(f"HTML Report: {report_paths['html_report']}")
        print(f"JSON Report: {report_paths['json_report']}")
        print(f"Log File: aws_cost_optimizer.log")
        print(f"{'='*60}\n")
        
        # Print summary
        summary_data = analysis_data.get('cost_analysis', {}).get('services_cost', [])
        if summary_data:
            print("Top 5 Highest Cost Services:")
            for i, service in enumerate(summary_data[:5], 1):
                print(f"  {i}. {service['service']}: ${service['total_cost']:.2f}")
        
    except KeyboardInterrupt:
        logger.info("Analysis interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Analysis failed: {str(e)}")
        sys.exit(1)

if __name__ == '__main__':
    main()
