"""
Reading and writing MATLAB .mat files.

MATLAB: load(filepath)  and  save(filepath, '-struct', 'S')

There are two kinds of .mat file:
  * "v7 and older"  -> read with scipy.io.loadmat
  * "v7.3" (HDF5)   -> read with h5py   (scipy cannot read these)

Whatever the file type, the contents are converted into plain Python
objects so the rest of forceGUI does not need to care:

  MATLAB value                     Python value
  -------------------------------  -----------------------------------------
  scalar number  (e.g. fs = 2000)  float
  vector         (1xN or Nx1)      1-D numpy array (float64)
  matrix         (MxN)             2-D numpy array (float64), same shape
  empty          ([])              empty numpy array
  logical array                    numpy bool array
  char / string  ('abc')           str
  cell array     ({...})           list (in MATLAB's element order)
  struct         (1x1)             dict   {field name: value}
  struct array   (1xN)             list of dicts

Note: all numbers become float64 (MATLAB's default "double"). MATLAB files
sometimes store doubles in a compressed integer form; this undoes that.
"""

import numpy as np
import scipy.io


# ===========================================================================
# LOADING
# ===========================================================================
def load_mat(filepath):
    """Load a .mat file and return a dict {variable name: value}."""
    try:
        # mat_dtype=True: give numbers back as MATLAB would see them (double),
        # not in the compressed form they were stored in.
        raw = scipy.io.loadmat(filepath, mat_dtype=True, squeeze_me=False,
                               struct_as_record=True, chars_as_strings=True)
    except NotImplementedError:
        # scipy raises this for v7.3 (HDF5) files
        return _load_mat_v73(filepath)

    result = {}
    for name, value in raw.items():
        # skip scipy's own bookkeeping entries (__header__, __version__, __globals__)
        if name.startswith("__"):
            continue
        result[name] = _convert_scipy_value(value)
    return result


def _convert_scipy_value(value):
    """Convert one value from scipy.io.loadmat into a plain Python value."""
    if not isinstance(value, np.ndarray):
        return value

    # --- struct (scipy gives a "structured array" with named fields) ---
    if value.dtype.names is not None:
        elements = []
        for element in value.ravel(order="F"):
            converted = {}
            for field_name in value.dtype.names:
                converted[field_name] = _convert_scipy_value(element[field_name])
            elements.append(converted)
        if len(elements) == 1:
            return elements[0]
        return elements

    # --- cell array (scipy gives an "object" array) ---
    if value.dtype == object:
        items = []
        for item in value.ravel(order="F"):
            items.append(_convert_scipy_value(item))
        return items

    # --- text ---
    if value.dtype.kind in ("U", "S"):
        if value.size == 0:
            return ""
        if value.size == 1:
            return str(value.ravel()[0])
        # a char matrix with several rows -> list of strings
        return [str(s) for s in value.ravel(order="F")]

    # --- MATLAB function handles / objects cannot be used in Python ---
    if value.dtype.kind == "V":
        return None

    return _tidy_numeric(value)


def _tidy_numeric(array):
    """Shape a numeric array the way the rest of forceGUI expects
    (scalar -> float, vector -> 1-D array, matrix -> 2-D array)."""
    if array.dtype == bool:
        array = array.copy()
    else:
        array = np.asarray(array, dtype=float)

    if array.size == 0:
        return np.array([])

    if array.size == 1:
        single = array.ravel()[0]
        if array.dtype == bool:
            return bool(single)
        return float(single)

    if array.ndim == 2 and (array.shape[0] == 1 or array.shape[1] == 1):
        # row or column vector -> plain 1-D array
        return array.ravel(order="F")

    return array


# ---------------------------------------------------------------------------
# v7.3 (HDF5) files
# ---------------------------------------------------------------------------
def _load_mat_v73(filepath):
    import h5py  # only needed for v7.3 files

    result = {}
    with h5py.File(filepath, "r") as f:
        for name in f.keys():
            # "#refs#" and "#subsystem#" are MATLAB's internal storage areas
            if name.startswith("#"):
                continue
            result[name] = _convert_h5_item(f, f[name])
    return result


def _convert_h5_item(f, item):
    import h5py

    matlab_class = item.attrs.get("MATLAB_class", b"")
    if isinstance(matlab_class, bytes):
        matlab_class = matlab_class.decode()

    # --- a struct is stored as an HDF5 group, one entry per field ---
    if isinstance(item, h5py.Group):
        return _convert_h5_struct(f, item)

    # --- an empty value is stored as a tiny array of its size, flagged as empty ---
    if item.attrs.get("MATLAB_empty", 0):
        if matlab_class == "char":
            return ""
        if matlab_class == "cell":
            return []
        return np.array([])

    data = item[()]

    # HDF5 stores MATLAB arrays transposed (MATLAB is column-major),
    # so transpose back to get MATLAB's shape.
    if isinstance(data, np.ndarray) and data.ndim == 2:
        data = data.T

    if matlab_class == "char":
        codes = np.asarray(data).ravel(order="F")
        return "".join(chr(int(c)) for c in codes)

    if matlab_class == "cell":
        items = []
        for reference in np.asarray(data).ravel(order="F"):
            items.append(_convert_h5_item(f, f[reference]))
        return items

    if matlab_class == "logical":
        return _tidy_numeric(np.asarray(data, dtype=bool))

    if matlab_class in ("function_handle", "") and data.dtype.kind == "O":
        return None

    return _tidy_numeric(np.asarray(data))


def _convert_h5_struct(f, group):
    """A struct in a v7.3 file. A 1x1 struct stores each field directly; a
    struct ARRAY stores, for every field, a list of references (one per element)."""
    import h5py

    field_names = [name for name in group.keys() if not name.startswith("#")]

    # Is this a struct array? Then the fields hold references and are not cells.
    is_struct_array = False
    for name in field_names:
        field = group[name]
        if isinstance(field, h5py.Dataset) and field.dtype == h5py.ref_dtype:
            field_class = field.attrs.get("MATLAB_class", b"")
            if isinstance(field_class, bytes):
                field_class = field_class.decode()
            if field_class != "cell":
                is_struct_array = True
                break

    if not is_struct_array:
        converted = {}
        for name in field_names:
            converted[name] = _convert_h5_item(f, group[name])
        return converted

    # struct array: build one dict per element
    n_elements = group[field_names[0]].size
    elements = [dict() for _ in range(n_elements)]
    for name in field_names:
        references = group[name][()].T.ravel(order="F")
        for i, reference in enumerate(references):
            elements[i][name] = _convert_h5_item(f, f[reference])
    if len(elements) == 1:
        return elements[0]
    return elements


# ===========================================================================
# SAVING
# ===========================================================================
def save_mat(filepath, variables):
    """MATLAB save(filepath, '-struct', 'S'): write each entry of the dict
    `variables` as its own variable in a .mat file that MATLAB can open.

    1-D arrays are saved as column vectors (Nx1), like forceGUI's MATLAB signals.
    """
    prepared = {}
    for name, value in variables.items():
        prepared[name] = _prepare_for_matlab(value)
    scipy.io.savemat(filepath, prepared, oned_as="column", do_compression=True)


def _prepare_for_matlab(value):
    """Convert Python values into something scipy.io.savemat writes as the
    matching MATLAB type (dict -> struct, list of dicts -> struct array, ...)."""
    if value is None:
        return np.zeros((0, 0))

    if isinstance(value, dict):
        prepared = {}
        for key, item in value.items():
            prepared[key] = _prepare_for_matlab(item)
        return prepared

    if isinstance(value, (list, tuple)):
        if len(value) == 0:
            return np.zeros((0, 0))

        # list of dicts -> MATLAB struct array (1xN)
        if all(isinstance(item, dict) for item in value):
            field_names = []
            for item in value:
                for key in item.keys():
                    if key not in field_names:
                        field_names.append(key)
            dtype = [(key, object) for key in field_names]
            struct_array = np.zeros((1, len(value)), dtype=dtype)
            for i, item in enumerate(value):
                for key in field_names:
                    struct_array[0, i][key] = _prepare_for_matlab(item.get(key))
            return struct_array

        # any other list -> MATLAB cell array (1xN)
        cell = np.empty((1, len(value)), dtype=object)
        for i, item in enumerate(value):
            cell[0, i] = _prepare_for_matlab(item)
        return cell

    return value
