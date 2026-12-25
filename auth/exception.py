class EmailDoesNotExists(Exception):
    pass


class EmailExistsOrDeleted(Exception):
    pass


class InvalidToken(Exception):
    pass


class WrongEmailOrPass(Exception):
    pass
