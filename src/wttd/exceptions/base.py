class WttdError(Exception):
    """
    Base class of every error raised by the client.

    Catch it to handle all request failures in one place. Invalid arguments are
    not wrapped: they raise :class:`ValueError`.

    **Usage**

    .. code-block:: python

        from wttd import WttdClient, WttdError

        with WttdClient() as wttd:
            try:
                print(wttd.top_items()[0].name)
            except WttdError as error:
                print(f"Request failed: {error}")
    """
