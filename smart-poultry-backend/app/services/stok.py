import uuid

from sqlmodel import Session, select

from app.models.fisik import Stok


def get_or_create_stok(session: Session, wadah_id: uuid.UUID, kunci: bool = False) -> Stok:
    """
    Ambil baris Stok wadah; dibuat (belum di-commit) bila belum ada, mis. data lama.
    kunci=True: SELECT ... FOR UPDATE sampai commit, agar perubahan stok bersamaan (isi ulang, koreksi, pengeluaran
    otomatis dari alat) tidak saling menimpa (lost update).
    """
    query = select(Stok).where(Stok.wadah_id == wadah_id)
    if kunci:
        query = query.with_for_update()
    stok = session.exec(query).first()
    if not stok:
        stok = Stok(wadah_id=wadah_id, jumlah_estimasi=0)
        session.add(stok)
        session.flush()
    return stok
