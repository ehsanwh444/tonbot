import inspect
import logging

from telegram import (
    ChatMemberAdministrator, ChatMemberBanned, ChatMemberLeft, ChatMemberMember,
    ChatMemberOwner, ChatMemberRestricted, Poll,
)


def make_tolerant(cls):
    orig = cls.de_json
    required = [
        n for n, p in inspect.signature(cls.__init__).parameters.items()
        if n not in ("self", "api_kwargs", "user", "status")
        and p.default is inspect.Parameter.empty
        and p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)
    ]

    def de_json(data, bot=None):
        if data is not None:
            data = dict(data)
            for k in required:
                data.setdefault(k, None)
        return orig(data, bot)

    cls.de_json = staticmethod(de_json)


for _cls in (ChatMemberAdministrator, ChatMemberBanned, ChatMemberLeft, ChatMemberMember,
             ChatMemberOwner, ChatMemberRestricted, Poll):
    try:
        make_tolerant(_cls)
    except Exception as e:
        logging.warning("qfix %s failed: %s", _cls.__name__, e)


#END
