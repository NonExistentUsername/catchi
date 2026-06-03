from catchi.adapters.repositories._base import LocalFileRepository
from catchi.adapters.repositories.cats.interfaces import ICatRepository
from catchi.domain.cat import Cat


class LocalFileCatRepository(LocalFileRepository[Cat], ICatRepository):
    def __init__(self, file_path: str):
        super().__init__(file_path, Cat, lambda cat: cat.cat_id)
