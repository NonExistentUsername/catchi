from catchi.adapters.repositories._base import LocalFileRepository
from catchi.adapters.repositories.houses.interfaces import IHouseRepository
from catchi.domain.house import House


class LocalFileHouseRepository(LocalFileRepository[House], IHouseRepository):
    def __init__(self, file_path: str):
        super().__init__(file_path, House, lambda house: house.house_id)
