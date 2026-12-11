from psycopg import AsyncConnection
from psycopg.rows import dict_row


async def connect():
    return await AsyncConnection.connect(connect_timeout=3, row_factory=dict_row)
