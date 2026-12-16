#!/bin/sh
set -eu

python manage.py migrate --noinput
python manage.py reset_ai_quotas
exec "$@"
