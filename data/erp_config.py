"""
ERP Connection Configuration

Settings for connecting to the 1C ERP system HTTP service.
"""

# ERP HTTP service endpoint
ERP_BASE_URL = "http://localhost:18765"

# HTTP Basic Auth credentials (if required by production 1C server)
ERP_AUTH_USERNAME = None
ERP_AUTH_PASSWORD = None

# Timeout for HTTP requests (seconds)
ERP_REQUEST_TIMEOUT = 10

# Polling interval for checking new orders (seconds)
ERP_POLL_INTERVAL = 300  # 5 minutes

# Enable/disable ERP integration
ERP_ENABLED = False  # Set to True to fetch orders from ERP instead of workshop_config.py
