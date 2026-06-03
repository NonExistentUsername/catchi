from catchi.adapters.repositories._base import IRepository
from catchi.domain.cat.cat import Cat


class ICatRepository(IRepository[Cat]):
    pass
