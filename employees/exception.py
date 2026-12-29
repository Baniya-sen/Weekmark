class VerificationPending(Exception):
    pass


class InvalidToken(Exception):
    pass


class EmpDoesNotExists(Exception):
    pass


class EmpAlreadyActive(Exception):
    pass


class NotAuthorized(Exception):
    pass


class TooManyInviteRetries(Exception):
    pass


class AvatarSizeNotInLimit(Exception):
    pass


class AvatarTypeCheckFailed(Exception):
    pass


class AvatarUploadingFailed(Exception):
    pass


class AvatarVerificationFailed(Exception):
    pass


class NoDataProvided(Exception):
    pass


class InvalidManager(Exception):
    pass
