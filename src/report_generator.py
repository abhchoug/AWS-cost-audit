import os
import json
from datetime import datetime
from typing import Dict, List
from jinja2 import Environment, FileSystemLoader
import plotly.graph_objects as go
import plotly.express as px
from plotly.offline import plot
import logging

class ReportGenerator:
    def __init__(self, output_dir: str = "reports"):
        """Initialize report generator"""
        self.output_dir = output_dir
        self.logger = logging.getLogger(__name__)
        
        # Create output directory if it doesn't exist
        os.makedirs(output_dir, exist_ok=True)
        
        # Create templates directory
        templates_dir = os.path.join(os.path.dirname(__file__), 'templates')
        os.makedirs(templates_dir, exist_ok=True)
        
        # Initialize Jinja2 environment
        self.jinja_env = Environment(loader=FileSystemLoader(templates_dir))
        
    def generate_html_report(self, analysis_data: Dict) -> str:
        """Generate comprehensive HTML report"""
        try:
            # Generate timestamp
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            report_filename = f"aws_cost_optimization_report_{timestamp}.html"
            report_path = os.path.join(self.output_dir, report_filename)
            
            # Create charts
            charts = self._create_charts(analysis_data)
            
            # Prepare summary data
            summary = self._create_summary(analysis_data)
            
            # Load and render template
            template = self.jinja_env.get_template('report_template.html')
            html_content = template.render(
                timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                summary=summary,
                charts=charts,
                analysis_data=analysis_data
            )
            
            # Write HTML file
            with open(report_path, 'w', encoding='utf-8') as f:
                f.write(html_content)
            
            self.logger.info(f"HTML report generated: {report_path}")
            return report_path
            
        except Exception as e:
            self.logger.error(f"Error generating HTML report: {str(e)}")
            raise
    
    def generate_json_report(self, analysis_data: Dict) -> str:
        """Generate JSON report for programmatic access"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            report_filename = f"aws_cost_analysis_{timestamp}.json"
            report_path = os.path.join(self.output_dir, report_filename)
            
            # Add metadata
            report_data = {
                'generated_at': datetime.now().isoformat(),
                'analysis_period_days': analysis_data.get('analysis_period_days', 30),
                'summary': self._create_summary(analysis_data),
                'detailed_analysis': analysis_data
            }
            
            with open(report_path, 'w', encoding='utf-8') as f:
                json.dump(report_data, f, indent=2, default=str)
            
            self.logger.info(f"JSON report generated: {report_path}")
            return report_path
            
        except Exception as e:
            self.logger.error(f"Error generating JSON report: {str(e)}")
            raise
    
    def _create_summary(self, analysis_data: Dict) -> Dict:
        """Create summary statistics from analysis data"""
        summary = {
            'total_services_analyzed': 0,
            'high_optimization_potential': 0,
            'medium_optimization_potential': 0,
            'low_optimization_potential': 0,
            'top_cost_services': [],
            'key_recommendations': []
        }
        
        try:
            # Analyze cost data
            cost_data = analysis_data.get('cost_analysis', {})
            if cost_data.get('services_cost'):
                summary['top_cost_services'] = cost_data['services_cost'][:5]  # Top 5
            
            # Count optimization potential across all services
            for service_type in ['ec2_analysis', 'rds_analysis', 'eks_analysis', 'ecs_analysis']:
                service_data = analysis_data.get(service_type, {})
                
                if service_type == 'ec2_analysis':
                    instances = service_data.get('instances', [])
                    volumes = service_data.get('volumes', [])
                    all_items = instances + volumes
                elif service_type == 'rds_analysis':
                    instances = service_data.get('instances', [])
                    clusters = service_data.get('clusters', [])
                    all_items = instances + clusters
                else:
                    all_items = service_data.get('clusters', [])
                
                summary['total_services_analyzed'] += len(all_items)
                
                for item in all_items:
                    potential = item.get('cost_optimization_potential', 'Low')
                    if potential == 'High':
                        summary['high_optimization_potential'] += 1
                    elif potential == 'Medium':
                        summary['medium_optimization_potential'] += 1
                    else:
                        summary['low_optimization_potential'] += 1
                    
                    # Collect recommendations
                    recommendations = item.get('recommendations', [])
                    summary['key_recommendations'].extend(recommendations)
            
            # Remove duplicate recommendations and limit to top 10
            summary['key_recommendations'] = list(set(summary['key_recommendations']))[:10]
            
        except Exception as e:
            self.logger.error(f"Error creating summary: {str(e)}")
        
        return summary
    
    def _create_charts(self, analysis_data: Dict) -> Dict:
        """Create charts for the HTML report"""
        charts = {}
        
        try:
            # Cost by service pie chart
            cost_data = analysis_data.get('cost_analysis', {}).get('services_cost', [])
            if cost_data:
                services = [item['service'] for item in cost_data[:10]]  # Top 10
                costs = [item['total_cost'] for item in cost_data[:10]]
                
                fig = px.pie(
                    values=costs, 
                    names=services, 
                    title='Top 10 AWS Services by Cost'
                )
                charts['cost_pie_chart'] = plot(fig, output_type='div', include_plotlyjs=False)
            
            # Optimization potential bar chart
            summary = self._create_summary(analysis_data)
            potential_labels = ['High', 'Medium', 'Low']
            potential_values = [
                summary['high_optimization_potential'],
                summary['medium_optimization_potential'],
                summary['low_optimization_potential']
            ]
            
            fig = go.Figure(data=[go.Bar(x=potential_labels, y=potential_values)])
            fig.update_layout(
                title='Resources by Cost Optimization Potential',
                xaxis_title='Optimization Potential',
                yaxis_title='Number of Resources'
            )
            charts['optimization_potential_chart'] = plot(fig, output_type='div', include_plotlyjs=False)
            
            # Service utilization chart
            service_utilizations = []
            service_names = []
            
            # EC2 utilization
            ec2_data = analysis_data.get('ec2_analysis', {}).get('instances', [])
            if ec2_data:
                avg_cpu = sum(inst.get('cpu_utilization', 0) for inst in ec2_data) / len(ec2_data)
                service_utilizations.append(avg_cpu)
                service_names.append('EC2 (CPU)')
            
            # RDS utilization
            rds_data = analysis_data.get('rds_analysis', {}).get('instances', [])
            if rds_data:
                avg_cpu = sum(inst.get('cpu_utilization', 0) for inst in rds_data) / len(rds_data)
                service_utilizations.append(avg_cpu)
                service_names.append('RDS (CPU)')
            
            # EKS utilization
            eks_data = analysis_data.get('eks_analysis', {}).get('clusters', [])
            if eks_data:
                avg_cpu = sum(cluster.get('avg_cpu_utilization', 0) for cluster in eks_data) / len(eks_data)
                service_utilizations.append(avg_cpu)
                service_names.append('EKS (CPU)')
            
            # ECS utilization
            ecs_data = analysis_data.get('ecs_analysis', {}).get('clusters', [])
            if ecs_data:
                avg_cpu = sum(cluster.get('cluster_cpu_utilization', 0) for cluster in ecs_data) / len(ecs_data)
                service_utilizations.append(avg_cpu)
                service_names.append('ECS (CPU)')
            
            if service_utilizations:
                fig = go.Figure(data=[go.Bar(x=service_names, y=service_utilizations)])
                fig.update_layout(
                    title='Average CPU Utilization by Service',
                    xaxis_title='Service',
                    yaxis_title='CPU Utilization (%)'
                )
                charts['utilization_chart'] = plot(fig, output_type='div', include_plotlyjs=False)
            
        except Exception as e:
            self.logger.error(f"Error creating charts: {str(e)}")
        
        return charts
