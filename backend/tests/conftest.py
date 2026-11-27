"""Shared real PostgreSQL isolation for reviewed-document storage tests."""
import os
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from drivepulse.storage.database import migrate


@pytest.fixture(scope='module')
def knowledge_database():
    url = os.environ.get('DRIVEPULSE_TEST_DATABASE_URL')
    if not url:
        pytest.skip('Set DRIVEPULSE_TEST_DATABASE_URL for isolated PostgreSQL knowledge tests')
    schema = 'knowledge_' + uuid4().hex
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    isolated = make_conninfo(url, options=f'-c search_path={schema}')
    try:
        migrate(isolated)
        migrate(isolated)
        yield isolated
    finally:
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
