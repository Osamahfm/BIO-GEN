from functools import lru_cache
from threading import Semaphore

_workers = Semaphore(2)


@lru_cache(maxsize=128)
def conformer(smiles):
    from rdkit import Chem
    from rdkit.Chem import AllChem
    if not smiles or '.' in smiles or len(smiles) > 4096:
        return None
    with _workers:
        try:
            mol = Chem.MolFromSmiles(smiles)
            if not mol or mol.GetNumAtoms() > 180:
                return None
            mol = Chem.AddHs(mol)
            params = AllChem.ETKDGv3()
            params.randomSeed = 42
            params.useRandomCoords = mol.GetNumAtoms() > 150
            params.maxIterations = 40
            params.timeout = 5
            if AllChem.EmbedMolecule(mol, params) < 0:
                return None
            return Chem.MolToMolBlock(mol)
        except (ValueError, RuntimeError, OverflowError):
            return None
