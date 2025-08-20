from typing import Dict, List
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

class NetworkingAnalyzer:
    def __init__(self, aws_session):
        """Initialize Networking analyzer with AWS session"""
        self.aws_session = aws_session
        self.logger = logging.getLogger(__name__)
        
    def analyze_resources(self, region: str = None) -> List[Dict]:
        """Analyze all networking resources for cost optimization opportunities"""
        all_resources = []
        
        try:
            # Analyze NAT Gateways
            nat_gateways = self.analyze_nat_gateways(region)
            all_resources.extend(nat_gateways)
            
            # Analyze Load Balancers
            load_balancers = self.analyze_load_balancers(region)
            all_resources.extend(load_balancers)
            
        except Exception as e:
            self.logger.error(f"Error in networking resources analysis: {str(e)}")
        
        return all_resources

    def analyze_nat_gateways(self, region: str = None) -> List[Dict]:
        """Analyze NAT Gateways for cost optimization opportunities"""
        nat_gateways_analysis = []
        
        try:
            regions = [region] if region else self.aws_session.get_available_regions('ec2')
            
            with ThreadPoolExecutor(max_workers=10) as executor:
                future_to_region = {
                    executor.submit(self._analyze_region_nat_gateways, reg): reg 
                    for reg in regions
                }
                
                for future in as_completed(future_to_region):
                    reg = future_to_region[future]
                    try:
                        region_nat_gateways = future.result()
                        nat_gateways_analysis.extend(region_nat_gateways)
                    except Exception as e:
                        self.logger.warning(f"Could not analyze NAT Gateways in region {reg}: {str(e)}")
                        
        except Exception as e:
            self.logger.error(f"Error analyzing NAT Gateways: {str(e)}")
        
        return nat_gateways_analysis
    
    def _analyze_region_nat_gateways(self, region: str) -> List[Dict]:
        """Analyze NAT Gateways in a specific region"""
        region_nat_gateways = []
        
        try:
            ec2_client = self.aws_session.get_client('ec2', region)
            
            # Get NAT Gateways
            response = ec2_client.describe_nat_gateways()
            
            for nat_gateway in response.get('NatGateways', []):
                nat_info = self._analyze_nat_gateway(ec2_client, nat_gateway, region)
                if nat_info:
                    region_nat_gateways.append(nat_info)
                    
        except Exception as e:
            self.logger.warning(f"Error analyzing NAT Gateways in region {region}: {str(e)}")
        
        return region_nat_gateways
    
    def _analyze_nat_gateway(self, ec2_client, nat_gateway: Dict, region: str) -> Dict:
        """Analyze individual NAT Gateway"""
        try:
            nat_gateway_id = nat_gateway['NatGatewayId']
            state = nat_gateway.get('State', 'unknown')
            vpc_id = nat_gateway.get('VpcId', '')
            subnet_id = nat_gateway.get('SubnetId', '')
            
            # Check if NAT Gateway has associated route tables
            route_tables_response = ec2_client.describe_route_tables(
                Filters=[
                    {'Name': 'route.nat-gateway-id', 'Values': [nat_gateway_id]}
                ]
            )
            
            associated_route_tables = len(route_tables_response.get('RouteTables', []))
            
            # Check for instances in private subnets that might use this NAT Gateway
            # This is a simplified check - in reality you'd need more complex VPC analysis
            subnets_response = ec2_client.describe_subnets(
                Filters=[
                    {'Name': 'vpc-id', 'Values': [vpc_id]},
                    {'Name': 'state', 'Values': ['available']}
                ]
            )
            
            private_subnets = []
            for subnet in subnets_response.get('Subnets', []):
                # Check if subnet has route to NAT Gateway
                subnet_route_response = ec2_client.describe_route_tables(
                    Filters=[
                        {'Name': 'association.subnet-id', 'Values': [subnet['SubnetId']]},
                        {'Name': 'route.nat-gateway-id', 'Values': [nat_gateway_id]}
                    ]
                )
                if subnet_route_response.get('RouteTables'):
                    private_subnets.append(subnet['SubnetId'])
            
            # Count instances in private subnets
            instances_count = 0
            if private_subnets:
                instances_response = ec2_client.describe_instances(
                    Filters=[
                        {'Name': 'subnet-id', 'Values': private_subnets},
                        {'Name': 'instance-state-name', 'Values': ['running', 'stopped']}
                    ]
                )
                
                for reservation in instances_response.get('Reservations', []):
                    instances_count += len(reservation.get('Instances', []))
            
            # Generate recommendations
            recommendations = self._generate_nat_gateway_recommendations(
                state, associated_route_tables, instances_count
            )
            
            # Determine optimization potential
            optimization_potential = self._assess_nat_gateway_optimization_potential(recommendations)
            
            # Estimate monthly cost (NAT Gateway: ~$45/month + data processing)
            estimated_monthly_cost = 45.0 if state == 'available' else 0
            
            return {
                'nat_gateway_id': nat_gateway_id,
                'region': region,
                'state': state,
                'vpc_id': vpc_id,
                'subnet_id': subnet_id,
                'associated_route_tables': associated_route_tables,
                'instances_using_nat': instances_count,
                'estimated_monthly_cost': estimated_monthly_cost,
                'recommendations': recommendations,
                'cost_optimization_potential': optimization_potential
            }
            
        except Exception as e:
            self.logger.warning(f"Error analyzing NAT Gateway {nat_gateway.get('NatGatewayId', 'unknown')}: {str(e)}")
            return None
    
    def _generate_nat_gateway_recommendations(self, state: str, route_tables: int, instances: int) -> List[str]:
        """Generate optimization recommendations for NAT Gateway"""
        recommendations = []
        
        if state != 'available':
            recommendations.append(f"NAT Gateway is in '{state}' state - consider cleanup if not needed")
        
        if route_tables == 0:
            recommendations.append("NAT Gateway has no associated route tables - may be unused")
        
        if instances == 0:
            recommendations.append("No instances found using this NAT Gateway - consider deletion")
        elif instances < 3:
            recommendations.append(f"Only {instances} instance(s) using NAT Gateway - consider NAT Instance for cost savings")
        
        if state == 'available' and instances == 0 and route_tables == 0:
            recommendations.append("Unused NAT Gateway incurring $45+/month - delete to save costs")
        
        return recommendations
    
    def _assess_nat_gateway_optimization_potential(self, recommendations: List[str]) -> str:
        """Assess cost optimization potential for NAT Gateway"""
        if not recommendations:
            return "Low"
        
        high_impact_keywords = ['unused', 'deletion', 'no instances', 'no associated']
        medium_impact_keywords = ['nat instance', 'few instances']
        
        for rec in recommendations:
            if any(keyword in rec.lower() for keyword in high_impact_keywords):
                return "High"
        
        for rec in recommendations:
            if any(keyword in rec.lower() for keyword in medium_impact_keywords):
                return "Medium"
        
        return "Low"
    
    def analyze_load_balancers(self, region: str = None) -> List[Dict]:
        """Analyze Load Balancers for cost optimization opportunities"""
        load_balancers_analysis = []
        
        try:
            regions = [region] if region else self.aws_session.get_available_regions('elbv2')
            
            with ThreadPoolExecutor(max_workers=10) as executor:
                future_to_region = {
                    executor.submit(self._analyze_region_load_balancers, reg): reg 
                    for reg in regions
                }
                
                for future in as_completed(future_to_region):
                    reg = future_to_region[future]
                    try:
                        region_load_balancers = future.result()
                        load_balancers_analysis.extend(region_load_balancers)
                    except Exception as e:
                        self.logger.warning(f"Could not analyze Load Balancers in region {reg}: {str(e)}")
                        
        except Exception as e:
            self.logger.error(f"Error analyzing Load Balancers: {str(e)}")
        
        return load_balancers_analysis
    
    def _analyze_region_load_balancers(self, region: str) -> List[Dict]:
        """Analyze Load Balancers in a specific region"""
        region_load_balancers = []
        
        try:
            # Analyze Application/Network Load Balancers (ELBv2)
            elbv2_client = self.aws_session.get_client('elbv2', region)
            
            # Get load balancers
            paginator = elbv2_client.get_paginator('describe_load_balancers')
            
            for page in paginator.paginate():
                for lb in page.get('LoadBalancers', []):
                    lb_info = self._analyze_load_balancer(elbv2_client, lb, region)
                    if lb_info:
                        region_load_balancers.append(lb_info)
            
            # Also check Classic Load Balancers (ELB)
            try:
                elb_client = self.aws_session.get_client('elb', region)
                classic_lbs_response = elb_client.describe_load_balancers()
                
                for classic_lb in classic_lbs_response.get('LoadBalancerDescriptions', []):
                    classic_lb_info = self._analyze_classic_load_balancer(elb_client, classic_lb, region)
                    if classic_lb_info:
                        region_load_balancers.append(classic_lb_info)
                        
            except Exception as e:
                self.logger.warning(f"Could not analyze Classic Load Balancers in region {region}: {str(e)}")
                        
        except Exception as e:
            self.logger.warning(f"Error analyzing Load Balancers in region {region}: {str(e)}")
        
        return region_load_balancers
    
    def _analyze_load_balancer(self, elbv2_client, lb: Dict, region: str) -> Dict:
        """Analyze individual Load Balancer (ALB/NLB)"""
        try:
            lb_arn = lb['LoadBalancerArn']
            lb_name = lb['LoadBalancerName']
            lb_type = lb.get('Type', 'application')
            state = lb.get('State', {}).get('Code', 'unknown')
            scheme = lb.get('Scheme', 'internal')
            
            # Get target groups
            target_groups_response = elbv2_client.describe_target_groups(
                LoadBalancerArn=lb_arn
            )
            target_groups = target_groups_response.get('TargetGroups', [])
            
            # Count healthy targets
            healthy_targets = 0
            total_targets = 0
            
            for tg in target_groups:
                tg_arn = tg['TargetGroupArn']
                try:
                    targets_response = elbv2_client.describe_target_health(
                        TargetGroupArn=tg_arn
                    )
                    targets = targets_response.get('TargetHealthDescriptions', [])
                    total_targets += len(targets)
                    healthy_targets += len([t for t in targets if t.get('TargetHealth', {}).get('State') == 'healthy'])
                except:
                    pass
            
            # Generate recommendations
            recommendations = self._generate_load_balancer_recommendations(
                lb_type, state, len(target_groups), total_targets, healthy_targets, scheme
            )
            
            # Determine optimization potential
            optimization_potential = self._assess_load_balancer_optimization_potential(recommendations)
            
            # Estimate monthly cost (ALB: ~$16/month, NLB: ~$16/month)
            base_cost = 16.0 if state == 'active' else 0
            estimated_monthly_cost = base_cost + (len(target_groups) * 0.008 * 24 * 30)  # Target group hour cost
            
            return {
                'load_balancer_name': lb_name,
                'load_balancer_arn': lb_arn,
                'region': region,
                'type': lb_type,
                'state': state,
                'scheme': scheme,
                'target_groups_count': len(target_groups),
                'total_targets': total_targets,
                'healthy_targets': healthy_targets,
                'health_percentage': (healthy_targets / total_targets * 100) if total_targets > 0 else 0,
                'estimated_monthly_cost': estimated_monthly_cost,
                'recommendations': recommendations,
                'cost_optimization_potential': optimization_potential
            }
            
        except Exception as e:
            self.logger.warning(f"Error analyzing Load Balancer {lb.get('LoadBalancerName', 'unknown')}: {str(e)}")
            return None
    
    def _analyze_classic_load_balancer(self, elb_client, classic_lb: Dict, region: str) -> Dict:
        """Analyze Classic Load Balancer"""
        try:
            lb_name = classic_lb['LoadBalancerName']
            scheme = classic_lb.get('Scheme', 'internal')
            instances = classic_lb.get('Instances', [])
            
            # Check instance health
            health_response = elb_client.describe_instance_health(
                LoadBalancerName=lb_name
            )
            
            healthy_instances = len([
                h for h in health_response.get('InstanceStates', []) 
                if h.get('State') == 'InService'
            ])
            
            recommendations = [
                "Classic Load Balancer is legacy - consider migrating to Application/Network Load Balancer"
            ]
            
            if len(instances) == 0:
                recommendations.append("No instances attached - consider deletion")
            elif healthy_instances == 0:
                recommendations.append("No healthy instances - investigate or consider deletion")
            
            return {
                'load_balancer_name': lb_name,
                'region': region,
                'type': 'classic',
                'scheme': scheme,
                'total_instances': len(instances),
                'healthy_instances': healthy_instances,
                'health_percentage': (healthy_instances / len(instances) * 100) if instances else 0,
                'estimated_monthly_cost': 18.0,  # Classic LB cost
                'recommendations': recommendations,
                'cost_optimization_potential': 'High' if len(instances) == 0 or healthy_instances == 0 else 'Medium'
            }
            
        except Exception as e:
            self.logger.warning(f"Error analyzing Classic Load Balancer {classic_lb.get('LoadBalancerName', 'unknown')}: {str(e)}")
            return None
    
    def _generate_load_balancer_recommendations(self, lb_type: str, state: str, target_groups: int, 
                                               total_targets: int, healthy_targets: int, scheme: str) -> List[str]:
        """Generate optimization recommendations for Load Balancer"""
        recommendations = []
        
        if state != 'active':
            recommendations.append(f"Load Balancer is in '{state}' state - investigate or cleanup")
        
        if target_groups == 0:
            recommendations.append("No target groups configured - Load Balancer may be unused")
        
        if total_targets == 0:
            recommendations.append("No targets configured - consider deletion if unused")
        elif healthy_targets == 0:
            recommendations.append("No healthy targets - investigate target health")
        elif healthy_targets < total_targets / 2:
            recommendations.append(f"Low target health ({healthy_targets}/{total_targets}) - investigate target issues")
        
        if scheme == 'internal' and total_targets < 2:
            recommendations.append("Internal Load Balancer with few targets - consider direct connection")
        
        return recommendations
    
    def _assess_load_balancer_optimization_potential(self, recommendations: List[str]) -> str:
        """Assess cost optimization potential for Load Balancer"""
        if not recommendations:
            return "Low"
        
        high_impact_keywords = ['unused', 'deletion', 'no targets', 'no target groups']
        medium_impact_keywords = ['investigate', 'few targets', 'low target health']
        
        for rec in recommendations:
            if any(keyword in rec.lower() for keyword in high_impact_keywords):
                return "High"
        
        for rec in recommendations:
            if any(keyword in rec.lower() for keyword in medium_impact_keywords):
                return "Medium"
        
        return "Low"
