import os
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import logging

class CostAnalyzer:
    def __init__(self, aws_session):
        """Initialize cost analyzer with AWS session"""
        self.aws_session = aws_session
        self.logger = logging.getLogger(__name__)
        
        # Initialize clients
        self.cost_explorer = aws_session.get_client('ce')  # Cost Explorer
        self.cloudwatch = aws_session.get_client('cloudwatch')
        
    def get_cost_and_usage(self, days: int = 30) -> Dict:
        """Get cost and usage data for the specified period"""
        try:
            end_date = datetime.now().date()
            start_date = end_date - timedelta(days=days)
            
            response = self.cost_explorer.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Granularity='DAILY',
                Metrics=['BlendedCost', 'UnblendedCost', 'UsageQuantity'],
                GroupBy=[
                    {'Type': 'DIMENSION', 'Key': 'SERVICE'},
                ]
            )
            
            return response
            
        except Exception as e:
            self.logger.error(f"Error getting cost and usage data: {str(e)}")
            return {}
    
    def get_rightsizing_recommendations(self) -> Dict:
        """Get rightsizing recommendations from Cost Explorer"""
        try:
            response = self.cost_explorer.get_rightsizing_recommendation(
                Service='AmazonEC2',
                Configuration={
                    'BenefitsConsidered': True,
                    'RecommendationTarget': 'SAME_INSTANCE_FAMILY'
                }
            )
            return response
        except Exception as e:
            self.logger.error(f"Error getting rightsizing recommendations: {str(e)}")
            return {}
    
    def get_reservation_recommendations(self) -> Dict:
        """Get reservation purchase recommendations"""
        try:
            response = self.cost_explorer.get_reservation_purchase_recommendation(
                Service='Amazon Elastic Compute Cloud - Compute',
                LookbackPeriodInDays='SIXTY_DAYS',
                TermInYears='ONE_YEAR',
                PaymentOption='NO_UPFRONT'
            )
            return response
        except Exception as e:
            self.logger.error(f"Error getting reservation recommendations: {str(e)}")
            return {}
    
    def get_savings_plans_recommendations(self) -> Dict:
        """Get Savings Plans recommendations"""
        try:
            response = self.cost_explorer.get_savings_plans_purchase_recommendation(
                SavingsPlansType='COMPUTE_SP',
                TermInYears='ONE_YEAR',
                PaymentOption='NO_UPFRONT',
                LookbackPeriodInDays='SIXTY_DAYS'
            )
            return response
        except Exception as e:
            self.logger.error(f"Error getting Savings Plans recommendations: {str(e)}")
            return {}
    
    def analyze_service_costs(self, cost_data: Dict) -> List[Dict]:
        """Analyze costs by service and identify top spenders"""
        services = []
        
        try:
            if 'ResultsByTime' in cost_data:
                service_totals = {}
                
                for result in cost_data['ResultsByTime']:
                    for group in result.get('Groups', []):
                        service = group['Keys'][0]
                        amount = float(group['Metrics']['BlendedCost']['Amount'])
                        
                        if service not in service_totals:
                            service_totals[service] = 0
                        service_totals[service] += amount
                
                # Sort services by cost (descending)
                for service, total_cost in sorted(service_totals.items(), key=lambda x: x[1], reverse=True):
                    services.append({
                        'service': service,
                        'total_cost': total_cost,
                        'currency': 'USD'
                    })
        
        except Exception as e:
            self.logger.error(f"Error analyzing service costs: {str(e)}")
        
        return services
