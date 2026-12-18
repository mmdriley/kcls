"""
Generic Web Application

Routes:
    /view/<token>: The dashboard. <token> must match APP_TOKEN.
    /:             Returns 404 "Nothing here"


Environment Variables:
    KCLS_SECRETS_BUCKET: Optional. Name of GCS bucket containing .env file.
    APP_TOKEN:      Secret token required in the URL to access the dashboard.
    KCLS_CREDS:     JSON string containing a list of account credentials.
                    Example: '[{"username": "u1", "password": "p1", "display_name": "Name"}]'
    KCLS_USERNAME:  (Fallback) Single account username if KCLS_CREDS is not set.
    KCLS_PASSWORD:  (Fallback) Single account password if KCLS_CREDS is not set.
"""

import asyncio
import hmac
import io
import json
import os
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import functions_framework
from dotenv import dotenv_values, load_dotenv
from flask import Flask, Request, abort, render_template
from flask.typing import ResponseReturnValue
from google.cloud import storage

import apiclient

load_dotenv()

app = Flask(__name__)

KCLS_TIMEZONE = ZoneInfo('America/Los_Angeles')


def get_config() -> dict[str, str]:
    """
    Retrieves configuration from GCS if KCLS_SECRETS_BUCKET is set,
    otherwise falls back to os.environ.
    """
    final_config = os.environ.copy()
    if bucket_name := os.environ.get('KCLS_SECRETS_BUCKET'):
        try:
            client = storage.Client()
            bucket = client.bucket(bucket_name)
            blob = bucket.blob('.env')
            content = blob.download_as_text()
            parsed = dotenv_values(stream=io.StringIO(content))
            final_config.update({k: v for k, v in parsed.items() if v is not None})
        except Exception as e:
            print(f'Error loading secrets from GCS: {e}')

    return final_config


def get_creds(config: dict[str, str]) -> list[dict[str, str]]:
    if 'KCLS_CREDS' in config:
        return json.loads(config['KCLS_CREDS'])
    # Fallback for local testing if KCLS_CREDS isn't set but individual env vars are
    if 'KCLS_USERNAME' in config and 'KCLS_PASSWORD' in config:
        return [
            {
                'username': config['KCLS_USERNAME'],
                'password': config['KCLS_PASSWORD'],
                'display_name': config.get('KCLS_DISPLAY_NAME', 'My Account'),
            }
        ]
    return []


async def process_cred(
    cred: dict[str, str],
    soon_threshold: date,
) -> dict[str, Any]:
    try:
        async with apiclient.KCLSClient() as client:
            await client.login(cred['username'], cred['password'])
            items = await client.get_checked_out_items()

        # Group by due date
        items.sort(key=lambda x: x.due_date)
        grouped_books = []
        if items:
            current_date = items[0].due_date
            current_group = []
            for item in items:
                if item.due_date != current_date:
                    grouped_books.append(
                        {
                            'date': current_date,
                            'books': current_group,
                            'is_due_soon': current_date <= soon_threshold,
                        }
                    )
                    current_date = item.due_date
                    current_group = []
                current_group.append(item)
            grouped_books.append(
                {
                    'date': current_date,
                    'books': current_group,
                    'is_due_soon': current_date <= soon_threshold,
                }
            )

        return {
            'display_name': cred.get('display_name', cred['username']),
            'grouped_books': grouped_books,
            'error': None,
        }
    except Exception as e:
        return {
            'display_name': cred.get('display_name', cred['username']),
            'grouped_books': [],
            'error': str(e),
        }


@app.route('/view/<token>')
async def view_checked_out(token: str) -> str | tuple[str, int]:
    config = get_config()
    app_token = config.get('APP_TOKEN')

    if not app_token:
        # Configuration error
        return 'Server misconfigured: APP_TOKEN missing', 500

    if not hmac.compare_digest(
        token.lower().encode('utf-8'), app_token.lower().encode('utf-8')
    ):
        abort(403)

    creds = get_creds(config)
    today = datetime.now(KCLS_TIMEZONE).date()
    soon_threshold = today + timedelta(days=7)

    tasks = [process_cred(cred, soon_threshold) for cred in creds]
    all_data = await asyncio.gather(*tasks)

    return render_template('index.html', accounts=all_data)


@app.route('/')
def index() -> tuple[str, int]:
    return 'Nothing here', 404


@functions_framework.http
def kcls_function(request: Request) -> ResponseReturnValue:
    """
    HTTP Cloud Function that wraps the Flask application.
    """
    # Create a request context using the environment from the request
    # Use request.environ to preserve as much as possible, but fallback to test_request_context if needed.
    # functions-framework requests are usually Werkzeug requests.

    internal_ctx = app.request_context(request.environ)
    try:
        internal_ctx.push()
        return app.full_dispatch_request()
    except Exception as e:
        return app.handle_user_exception(e)
    finally:
        internal_ctx.pop()


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=int(os.environ.get('PORT', '8080')))
