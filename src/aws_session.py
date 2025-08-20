import os
import boto3
from datetime import datetime, timedelta
from dotenv import load_dotenv
import logging

class AWSSession:
    def __init__(self):
        """Initialize AWS session with credentials from environment or profile"""
        load_dotenv()
        
        # Setup logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # Initialize session
        self.session = self._create_session()
        
        # Test the session
        self._test_session()
        
    def _test_session(self):
        """Test the AWS session to ensure it's working"""
        try:
            # Try to get caller identity to test credentials
            sts_client = self.session.client('sts')
            identity = sts_client.get_caller_identity()
            self.logger.info(f"AWS session validated for account: {identity.get('Account')}")
        except Exception as e:
            self.logger.error(f"AWS session validation failed: {str(e)}")
            self.logger.error("Please check your AWS credentials and permissions")
            # Don't raise here to allow the app to continue with limited functionality
        
    def _create_session(self):
        """Create AWS session using environment variables or profile"""
        try:
            # Try using AWS profile first
            profile_name = os.getenv('AWS_PROFILE')
            if profile_name:
                self.logger.info(f"Using AWS profile: {profile_name}")
                return boto3.Session(profile_name=profile_name)
            
            # Fall back to access keys
            access_key = os.getenv('AWS_ACCESS_KEY_ID')
            secret_key = os.getenv('AWS_SECRET_ACCESS_KEY')
            session_token = os.getenv('AWS_SESSION_TOKEN')
            region = os.getenv('AWS_DEFAULT_REGION') or os.getenv('AWS_REGION')
            
            # If no region is set in environment, try to get it from AWS CLI config
            if not region:
                try:
                    import subprocess
                    result = subprocess.run(['aws', 'configure', 'get', 'region'], 
                                          capture_output=True, text=True, timeout=5)
                    if result.returncode == 0 and result.stdout.strip():
                        region = result.stdout.strip()
                        self.logger.info(f"Using region from AWS CLI config: {region}")
                except Exception:
                    pass
            
            # Default to us-east-1 if still no region
            if not region:
                region = 'us-east-1'
            
            if access_key and secret_key:
                self.logger.info("Using AWS access keys from environment")
                self.logger.info(f"Using region: {region}")
                session_params = {
                    'aws_access_key_id': access_key,
                    'aws_secret_access_key': secret_key,
                    'region_name': region
                }
                
                # Add session token if it exists (for temporary credentials)
                if session_token:
                    self.logger.info("Using temporary AWS credentials with session token")
                    session_params['aws_session_token'] = session_token
                
                return boto3.Session(**session_params)
            
            # Use default AWS configuration
            self.logger.info("Using default AWS configuration")
            return boto3.Session()
            
        except Exception as e:
            self.logger.error(f"Failed to create AWS session: {str(e)}")
            raise
    
    def get_client(self, service_name, region=None):
        """Get AWS service client"""
        try:
            if region:
                return self.session.client(service_name, region_name=region)
            return self.session.client(service_name)
        except Exception as e:
            self.logger.error(f"Failed to create {service_name} client: {str(e)}")
            raise
    
    def get_resource(self, service_name, region=None):
        """Get AWS service resource"""
        try:
            if region:
                return self.session.resource(service_name, region_name=region)
            return self.session.resource(service_name)
        except Exception as e:
            self.logger.error(f"Failed to create {service_name} resource: {str(e)}")
            raise
    
    def get_available_regions(self, service_name='ec2', target_regions=None):
        """Get list of available regions for a service"""
        if target_regions:
            # Use explicitly provided regions
            self.logger.info(f"Using specified target regions: {target_regions}")
            return target_regions if isinstance(target_regions, list) else [target_regions]
            
        # Default to us-gov-east-1 region to avoid credential scope issues
        default_regions = ['us-gov-east-1']
        self.logger.info(f"Using default region: {default_regions}")
        return default_regions
