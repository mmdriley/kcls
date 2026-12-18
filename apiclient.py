import asyncio
import dataclasses
from datetime import date
from typing import Self

import httpx


@dataclasses.dataclass
class CheckedOutItem:
    title: str
    author: str
    barcode: str
    due_date: date


GATEWAY_BASE = 'https://gateway.bibliocommons.com/v2/libraries/kcls'
CHECKOUTS_PAGE_SIZE = 100


class KCLSClient:
    def __init__(self):
        self.session_id: str | None = None
        self.auth_token: str | None = None
        self.account_id: int | None = None
        self.client = httpx.AsyncClient()

    async def aclose(self):
        await self.client.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object):
        await self.aclose()

    async def login(self, username: str, password: str):
        r = await self.client.post(
            f'{GATEWAY_BASE}/sessions',
            json={
                'username': username,
                'password': password,
            },
            headers={'Accept': 'application/json'},
        )
        if r.status_code == 401:
            raise ValueError('Invalid credentials')  # prettier error for common case
        r.raise_for_status()

        data = r.json()
        auth = data['auth']
        self.session_id = auth['sessionId']
        self.auth_token = auth['authToken']
        assert self.session_id and self.auth_token

        # BiblioCommons separates the logged-in user (`currentUserId`) from their
        # borrowing account (`accountId`, required by `/checkouts`). A user's
        # linked borrowing account IDs live in `entities.users[uid].accounts`;
        # we take the primary (first) account. If that list is absent, fall back
        # to the keys of `entities.accounts` (a `{account_id: {...}}` map).
        entities = data['entities']
        user = entities.get('users', {}).get(str(auth['currentUserId']), {})
        account_ids = user.get('accounts') or list(entities['accounts'])
        self.account_id = int(account_ids[0])

        self.client.headers.update(
            {
                'X-Session-Id': self.session_id,
                'X-Access-Token': self.auth_token,
                'Accept': 'application/json',
            }
        )

    async def get_checked_out_items(
        self, page_size: int = CHECKOUTS_PAGE_SIZE
    ) -> list[CheckedOutItem]:
        assert self.session_id and self.auth_token and self.account_id is not None
        account_id = self.account_id

        async def get_page(page: int):
            r = await self.client.get(
                f'{GATEWAY_BASE}/checkouts',
                params={
                    'accountId': account_id,
                    'page': page,
                    'size': page_size,
                    'locale': 'en-US',
                },
            )
            r.raise_for_status()
            return r.json()

        first_page = await get_page(1)
        total_pages = (
            first_page.get('borrowing', {})
            .get('checkouts', {})
            .get('pagination', {})
            .get('pages', 1)
        )
        pages = [first_page]
        if total_pages > 1:
            pages.extend(
                await asyncio.gather(
                    *(get_page(page) for page in range(2, total_pages + 1))
                )
            )

        items = []
        for page_data in pages:
            entities = page_data.get('entities', {})
            checkouts = entities.get('checkouts', {})
            bibs = entities.get('bibs', {})
            checkout_ids = (
                page_data.get('borrowing', {}).get('checkouts', {}).get('items')
            )
            if checkout_ids is None:
                checkout_ids = list(checkouts.keys())

            for cid in checkout_ids:
                checkout = checkouts.get(cid)
                if not checkout:
                    continue

                metadata_id = checkout.get('metadataId')
                brief = (
                    bibs.get(metadata_id, {}).get('briefInfo', {})
                    if metadata_id
                    else {}
                )
                title = brief.get('title') or checkout.get('bibTitle') or ''
                if sub_title := brief.get('subtitle'):
                    title = f'{title}: {sub_title}'

                author = '; '.join(brief.get('authors') or [])
                barcode = checkout.get('barcode') or ''
                due_date = date.fromisoformat(checkout['dueDate'][:10])

                items.append(CheckedOutItem(title, author, barcode, due_date))

        return items
