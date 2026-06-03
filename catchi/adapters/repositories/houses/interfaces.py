from catchi.adapters.repositories._base import IRepository
from catchi.domain.house import House


class IHouseRepository(IRepository[House]):
    pass
