#!/bin/bash

# Start supervisord to manage all processes
# This ensures parity with the Docker-based workflow
exec /usr/bin/supervisord -c /app/supervisord.conf
