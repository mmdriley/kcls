import dataclasses
from datetime import date, datetime
from typing import Self

import httpx
from bs4 import BeautifulSoup, Tag


def must[T](v: T | None) -> T:
    assert v is not None
    return v


@dataclasses.dataclass
class CheckedOutItem:
    title: str
    author: str
    barcode: str
    due_date: date


SESSIONS_URI = 'https://gateway.bibliocommons.com/v2/libraries/kcls/sessions'


class KCLSClient:
    def __init__(self):
        self.session_id: str | None = None
        self.auth_token: str | None = None
        self.client = httpx.AsyncClient()

    async def aclose(self):
        await self.client.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object):
        await self.aclose()

    async def login(self, username: str, password: str):
        r = await self.client.post(
            SESSIONS_URI,
            json={
                'username': username,
                'password': password,
            },
        )
        if r.status_code == 401:
            raise ValueError('Invalid credentials')  # prettier error for common case
        r.raise_for_status()

        self.session_id = r.json()['auth']['sessionId']
        self.auth_token = r.json()['auth']['authToken']
        assert self.session_id and self.auth_token

        self.client.cookies.delete('session_id')
        self.client.cookies.delete('bc_access_token')
        self.client.cookies.set(
            'session_id', self.session_id, domain='kcls.bibliocommons.com'
        )
        self.client.cookies.set(
            'bc_access_token', self.auth_token, domain='kcls.bibliocommons.com'
        )

    async def get_checked_out_items(self) -> list[CheckedOutItem]:
        assert self.session_id and self.auth_token

        r = await self.client.get(
            'https://kcls.bibliocommons.com/v2/print/checkedout',
        )
        r.raise_for_status()

        soup = BeautifulSoup(r.text, 'html.parser')
        table = must(soup.select_one('div.cp-print-table table'))

        def select_text(row: Tag, css: str) -> str:
            return must(row.select_one(css)).text

        items = []
        for row in table.select('tbody tr'):
            title = select_text(row, 'td.item-title .main-title')
            sub_title = select_text(row, 'td.item-title .sub-title')

            if sub_title:
                title = f'{title}: {sub_title}'

            author = select_text(row, 'td.item-author')
            barcode = select_text(row, 'td.item-callnumber p.barcode')
            due = select_text(
                row,
                'td.item-status div.cp-checked-out-status-overview > div:nth-of-type(1) > span.field-value',
            )  # e.g. Feb 07, 2026
            due_date = datetime.strptime(due, '%b %d, %Y').date()

            items.append(CheckedOutItem(title, author, barcode, due_date))

        # TODO: someday I will probably need to add pagination support.
        # For the /v2/print/checkedout endpoint, it works with `?page=2` etc.
        # This div below will say e.g. "Page 1 of 0" [sic], "Page 1 of 1", "Page 1 of 2", etc.
        page_info = must(  # noqa: F841
            soup.select_one('div.cp-checked-out-print-list div.page-info')
        ).text

        return items
