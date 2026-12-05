#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Widget de batterie pour manette PS5 (DualSense / DualSense Edge) — Windows.

Lit le niveau de batterie de la manette directement dans ses rapports HID
(USB ou Bluetooth) via l'API Windows, SANS aucune dépendance externe
(ctypes + tkinter uniquement).

Fonctionnalités :
  * Fenêtre flottante redimensionnable, derrière les autres fenêtres par défaut.
  * Icône dans la zone de notification (barre des tâches) : clic gauche pour
    afficher/masquer, clic droit pour le menu.
  * La fenêtre apparaît automatiquement quand la manette s'allume, et se
    masque quand elle s'éteint (option désactivable).
  * Démarrage automatique avec Windows (option désactivable).

Lancement :
    py widget_batterie_ps5.py            -> fenêtre (widget)
    py widget_batterie_ps5.py --once     -> lit et affiche la batterie une fois
    py widget_batterie_ps5.py --list     -> liste les périphériques Sony détectés
"""

import ctypes
import math
import os
import struct
import sys
import threading
import time
import webbrowser
import zlib
from ctypes import wintypes, byref, sizeof, POINTER

# ---------------------------------------------------------------------------
# Identifiants des manettes
# ---------------------------------------------------------------------------
SONY_VID = 0x054C
DUALSENSE_PIDS = {
    0x0CE6: "DualSense",
    0x0DF2: "DualSense Edge",
}

# ---------------------------------------------------------------------------
# Constantes Windows
# ---------------------------------------------------------------------------
DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
FILE_FLAG_OVERLAPPED = 0x40000000

WAIT_OBJECT_0 = 0x00000000
WAIT_TIMEOUT = 0x00000102
ERROR_IO_PENDING = 997
ERROR_OPERATION_ABORTED = 995
ERROR_ALREADY_EXISTS = 183

INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

ULONG_PTR = ctypes.c_size_t

# ---------------------------------------------------------------------------
# Structures Windows (HID / SetupAPI)
# ---------------------------------------------------------------------------
class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("InterfaceClassGuid", GUID),
        ("Flags", wintypes.DWORD),
        ("Reserved", ULONG_PTR),
    ]


class SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("DevicePath", wintypes.WCHAR * 1),
    ]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Size", wintypes.DWORD),
        ("VendorID", ctypes.c_ushort),
        ("ProductID", ctypes.c_ushort),
        ("VersionNumber", ctypes.c_ushort),
    ]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [
        ("Internal", ULONG_PTR),
        ("InternalHigh", ULONG_PTR),
        ("Offset", wintypes.DWORD),
        ("OffsetHigh", wintypes.DWORD),
        ("hEvent", wintypes.HANDLE),
    ]


# ---------------------------------------------------------------------------
# Chargement des DLL et prototypes
# ---------------------------------------------------------------------------
hid = ctypes.WinDLL("hid.dll")
setupapi = ctypes.WinDLL("setupapi.dll")
kernel32 = ctypes.WinDLL("kernel32.dll")
user32 = ctypes.WinDLL("user32.dll")
shell32 = ctypes.WinDLL("shell32.dll")

# --- hid.dll ---
hid.HidD_GetHidGuid.argtypes = [POINTER(GUID)]
hid.HidD_GetHidGuid.restype = None

hid.HidD_GetAttributes.argtypes = [wintypes.HANDLE, POINTER(HIDD_ATTRIBUTES)]
hid.HidD_GetAttributes.restype = wintypes.BOOL

hid.HidD_GetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
hid.HidD_GetFeature.restype = wintypes.BOOL

# --- setupapi.dll ---
setupapi.SetupDiGetClassDevsW.argtypes = [
    POINTER(GUID), ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
]
setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p

setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, POINTER(GUID), wintypes.DWORD,
    POINTER(SP_DEVICE_INTERFACE_DATA),
]
setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL

setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    ctypes.c_void_p, POINTER(SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p,
    wintypes.DWORD, POINTER(wintypes.DWORD), ctypes.c_void_p,
]
setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL

setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL

# --- kernel32.dll ---
kernel32.CreateFileW.argtypes = [
    ctypes.c_wchar_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
]
kernel32.CreateFileW.restype = wintypes.HANDLE

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

kernel32.GetLastError.restype = wintypes.DWORD

kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE

kernel32.CreateEventW.argtypes = [
    ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, ctypes.c_wchar_p,
]
kernel32.CreateEventW.restype = wintypes.HANDLE

kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.SetEvent.restype = wintypes.BOOL

kernel32.ResetEvent.argtypes = [wintypes.HANDLE]
kernel32.ResetEvent.restype = wintypes.BOOL

kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD

kernel32.ReadFile.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
    POINTER(wintypes.DWORD), POINTER(OVERLAPPED),
]
kernel32.ReadFile.restype = wintypes.BOOL

kernel32.GetOverlappedResult.argtypes = [
    wintypes.HANDLE, POINTER(OVERLAPPED), POINTER(wintypes.DWORD), wintypes.BOOL,
]
kernel32.GetOverlappedResult.restype = wintypes.BOOL

kernel32.CancelIoEx.argtypes = [wintypes.HANDLE, POINTER(OVERLAPPED)]
kernel32.CancelIoEx.restype = wintypes.BOOL


# ---------------------------------------------------------------------------
# Énumération des périphériques HID
# ---------------------------------------------------------------------------
def iter_hid_devices():
    """Générateur : (chemin, vendor_id, product_id) pour chaque périphérique HID."""
    guid = GUID()
    hid.HidD_GetHidGuid(byref(guid))

    dev_info = setupapi.SetupDiGetClassDevsW(
        byref(guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    )
    if dev_info == INVALID_HANDLE_VALUE:
        return

    try:
        idx = 0
        while True:
            iface = SP_DEVICE_INTERFACE_DATA()
            iface.cbSize = sizeof(SP_DEVICE_INTERFACE_DATA)
            if not setupapi.SetupDiEnumDeviceInterfaces(
                dev_info, None, byref(guid), idx, byref(iface)
            ):
                break
            idx += 1

            required = wintypes.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(
                dev_info, byref(iface), None, 0, byref(required), None
            )
            if required.value == 0:
                continue

            detail = ctypes.create_string_buffer(required.value)
            detail_ptr = ctypes.cast(
                detail, POINTER(SP_DEVICE_INTERFACE_DETAIL_DATA_W)
            )
            detail_ptr.contents.cbSize = sizeof(SP_DEVICE_INTERFACE_DETAIL_DATA_W)
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(
                dev_info, byref(iface), detail, required, None, None
            ):
                continue

            base = ctypes.cast(detail, ctypes.c_void_p).value
            path = ctypes.wstring_at(
                base + SP_DEVICE_INTERFACE_DETAIL_DATA_W.DevicePath.offset
            )

            handle = kernel32.CreateFileW(
                path, GENERIC_READ | GENERIC_WRITE,
                FILE_SHARE_READ | FILE_SHARE_WRITE, None,
                OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None,
            )
            if handle == INVALID_HANDLE_VALUE:
                continue

            attrs = HIDD_ATTRIBUTES()
            attrs.Size = sizeof(HIDD_ATTRIBUTES)
            if hid.HidD_GetAttributes(handle, byref(attrs)):
                yield path, attrs.VendorID, attrs.ProductID
            kernel32.CloseHandle(handle)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(dev_info)


def find_dualsense():
    """Ouvre la première manette PS5 trouvée, renvoie (handle, nom) ou None."""
    for path, vid, pid in iter_hid_devices():
        if vid == SONY_VID and pid in DUALSENSE_PIDS:
            handle = kernel32.CreateFileW(
                path, GENERIC_READ | GENERIC_WRITE,
                FILE_SHARE_READ | FILE_SHARE_WRITE, None,
                OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None,
            )
            if handle != INVALID_HANDLE_VALUE:
                wake_dualsense(handle)
                return handle, DUALSENSE_PIDS[pid]
    return None


def wake_dualsense(handle):
    """Déclenche l'envoi du rapport complet (batterie) par la manette.

    En Bluetooth, la DualSense ne transmet par défaut que le rapport « simple »
    (boutons + sticks, sans batterie). Elle ne bascule vers le rapport complet
    (0x31, 78 octets, avec la batterie) que lorsqu'un hôte lui demande ses
    données de calibration. On fait donc cette demande dès la connexion, pour
    que le pourcentage soit correct sans avoir à lancer un jeu.
    """
    try:
        buf = (ctypes.c_ubyte * 41)()
        buf[0] = 0x05  # rapport de calibration (feature report)
        return bool(hid.HidD_GetFeature(handle, ctypes.cast(buf, ctypes.c_void_p), 41))
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Lecture et décodage de la batterie
# ---------------------------------------------------------------------------
def parse_report(data):
    """Décode un rapport d'entrée HID. Renvoie (level, status, connection) ou None.

    `level` va de 0 à 10 : la manette ne transmet que 11 paliers de 10 %,
    il n'existe pas de valeur plus fine dans le rapport HID.

    Les longueurs sont fiables : 64 octets = USB, 78 octets = Bluetooth
    étendu. Selon la pile Windows, le rapport Bluetooth arrive avec l'ID
    0x31 (référence) ou 0x01 (même charge utile) : on accepte les deux.
    """
    n = len(data)
    if n == 64:                            # USB
        offset = 53
        conn = "USB"
    elif n == 78:                          # Bluetooth (rapport étendu)
        offset = 54
        conn = "Bluetooth"
    else:
        return None                        # rapport court BT ou inconnu

    if n <= offset:
        return None

    byte = data[offset]
    level = byte & 0x0F            # 0..10  (0 = 0-9 %, 10 = 100 %)
    status = (byte >> 4) & 0x0F    # 0=décharge, 1=charge, 2=pleine, ...

    return level, status, conn


def level_to_percent(level, status):
    """Convertit un palier 0..10 en pourcentage « milieu de plage ».

    (0 -> 5 %, 1 -> 15 %, ... 10 -> 100 %). C'est la valeur exacte que
    transmet la manette : le widget peut ensuite l'estimer à 1 % près.
    """
    if status == 0x2:
        return 100
    return min(level * 10 + 5, 100)


def read_once(handle, timeout=4.0):
    """Lit les rapports jusqu'à obtenir une valeur de batterie (ou timeout)."""
    event = kernel32.CreateEventW(None, False, False, None)
    ov = OVERLAPPED()
    ov.hEvent = event
    buf = (ctypes.c_ubyte * 128)()
    start = time.time()
    try:
        while time.time() - start < timeout:
            nread = wintypes.DWORD(0)
            kernel32.ResetEvent(event)
            ok = kernel32.ReadFile(handle, buf, 128, byref(nread), byref(ov))
            if not ok:
                err = kernel32.GetLastError()
                if err == ERROR_IO_PENDING:
                    if kernel32.WaitForSingleObject(event, 500) != WAIT_OBJECT_0:
                        continue
                    if not kernel32.GetOverlappedResult(
                        handle, byref(ov), byref(nread), False
                    ):
                        break
                elif err == ERROR_OPERATION_ABORTED:
                    continue
                else:
                    break
            parsed = parse_report(bytes(buf[:nread.value]))
            if parsed:
                level, status, conn = parsed
                return level_to_percent(level, status), status, conn
    finally:
        kernel32.CloseHandle(event)
    return None


def read_battery_loop(handle, state):
    """Boucle de lecture continue, met à jour `state` tant que la manette émet."""
    event = kernel32.CreateEventW(None, False, False, None)
    ov = OVERLAPPED()
    ov.hEvent = event
    buf = (ctypes.c_ubyte * 128)()
    try:
        while not state.stop:
            if state.reconnect:
                state.reconnect = False
                break

            nread = wintypes.DWORD(0)
            kernel32.ResetEvent(event)
            ok = kernel32.ReadFile(handle, buf, 128, byref(nread), byref(ov))
            if not ok:
                err = kernel32.GetLastError()
                if err == ERROR_IO_PENDING:
                    if kernel32.WaitForSingleObject(event, 1000) != WAIT_OBJECT_0:
                        kernel32.CancelIoEx(handle, byref(ov))
                        continue
                    if not kernel32.GetOverlappedResult(
                        handle, byref(ov), byref(nread), False
                    ):
                        break
                elif err == ERROR_OPERATION_ABORTED:
                    continue
                else:
                    break

            parsed = parse_report(bytes(buf[:nread.value]))
            if parsed:
                level, status, conn = parsed
                state.update(level, status, conn)
    finally:
        kernel32.CloseHandle(event)


# ---------------------------------------------------------------------------
# État partagé entre le thread de lecture et l'interface
# ---------------------------------------------------------------------------
class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.stop = False
        self.reconnect = False
        self.name = ""
        self.connected = False
        self.level = None          # palier brut 0..10 envoyé par la manette
        self.percent = None        # milieu du palier (valeur « exacte »)
        self.status = None
        self.conn = ""
        self.estimate = True       # affichage estimé à 1 % entre deux paliers
        self._anchor = None        # point de départ de l'estimation
        self._anchor_at = 0.0
        self._level_at = 0.0       # instant du dernier changement de palier
        self._level_span = DEFAULT_LEVEL_SECONDS

    def update(self, level, status, conn):
        """Reçoit un palier brut (0..10) et met à jour l'état partagé."""
        now = time.monotonic()
        with self.lock:
            self.connected = True
            self.status = status
            self.conn = conn

            if status == 0x2:                      # pleine
                self.level = level
                self.percent = 100
                self._anchor = 100.0
                self._anchor_at = now
                self._level_at = now
                return

            if level != self.level:
                # Durée réelle du palier précédent : elle sert à caler
                # l'estimation sur le rythme de décharge de l'utilisateur.
                if self.level is not None and level < self.level and self._level_at:
                    span = now - self._level_at
                    if 60.0 < span < 8 * 3600.0:
                        self._level_span = 0.5 * self._level_span + 0.5 * span
                self._level_at = now
                self.level = level

                lo = min(level * 10, 100)
                hi = min(lo + 9, 100)
                if self.percent is not None and level * 10 + 5 < self.percent:
                    # On descend d'un palier : on repart du haut pour que
                    # l'affichage reste continu (90 % -> 89 %).
                    self._anchor = float(hi)
                else:
                    # Première lecture ou remontée : milieu du palier.
                    self._anchor = float(min(level * 10 + 5, 100))
                self._anchor_at = now

            self.percent = min(level * 10 + 5, 100)

    def _display_percent(self):
        """Estime le niveau à 1 % près entre deux paliers (verrou déjà pris)."""
        if self.percent is None:
            return None
        if not self.estimate or self.status != 0x0 or self.level is None:
            return int(round(self.percent))

        lo = min(self.level * 10, 100)
        span = max(60.0, self._level_span)
        frac = (time.monotonic() - self._anchor_at) / span
        frac = max(0.0, min(1.0, frac))
        value = self._anchor - frac * (self._anchor - lo)
        return int(round(max(lo, min(self._anchor, value))))

    def set_disconnected(self):
        with self.lock:
            self.connected = False
            self.level = None
            self.percent = None
            self.status = None
            self.conn = ""

    def snapshot(self):
        with self.lock:
            return (self.connected, self._display_percent(),
                    self.status, self.conn, self.name)


def reader_thread(state):
    """Thread d'arrière-plan : se connecte à la manette et lit en continu."""
    while not state.stop:
        res = find_dualsense()
        if res is None:
            state.set_disconnected()
            time.sleep(2.0)
            continue

        handle, name = res
        with state.lock:
            state.name = name
            state.connected = True

        read_battery_loop(handle, state)
        kernel32.CloseHandle(handle)
        state.set_disconnected()
        time.sleep(1.0)


# ---------------------------------------------------------------------------
# Icône de batterie (générée à la volée, PNG inclus dans un .ico)
# ---------------------------------------------------------------------------
def _point_in_poly(x, y, poly):
    inside = False
    n = len(poly) // 2
    j = n - 1
    for i in range(n):
        xi, yi = poly[2 * i], poly[2 * i + 1]
        xj, yj = poly[2 * j], poly[2 * j + 1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _make_battery_ico(path):
    """Génère un fichier .ico 32x32 représentant une batterie pleine."""
    W = H = 32
    px = bytearray(W * H * 4)  # RGBA, transparent par défaut

    def setp(x, y, color):
        if 0 <= x < W and 0 <= y < H:
            i = (y * W + x) * 4
            px[i:i + 4] = bytes(color)

    GREEN = (48, 209, 88, 255)
    WHITE = (236, 240, 244, 255)

    x1, y1, x2, y2 = 4, 9, 24, 23
    # corps rempli
    for y in range(y1, y2 + 1):
        for x in range(x1, x2 + 1):
            setp(x, y, GREEN)
    # bordure
    for y in range(y1, y2 + 1):
        for x in range(x1, x2 + 1):
            if x in (x1, x1 + 1, x2 - 1, x2) or y in (y1, y1 + 1, y2 - 1, y2):
                setp(x, y, WHITE)
    # ergot
    for y in range(13, 19):
        for x in range(24, 29):
            setp(x, y, WHITE)
    # éclair
    bolt = [15, 9, 11, 16, 14, 16, 12, 22, 18, 15, 15, 15]
    for y in range(H):
        for x in range(W):
            if _point_in_poly(x, y, bolt):
                setp(x, y, WHITE)

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0)  # 8 bits, RGBA
    raw = b"".join(b"\x00" + bytes(px[y * W * 4:(y + 1) * W * 4]) for y in range(H))
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )

    icondir = struct.pack("<HHH", 0, 1, 1)  # réservé, type=icône, nb=1
    entry = struct.pack("<BBBBHHII", W, H, 0, 0, 1, 32, len(png), 6 + 16)
    with open(path, "wb") as f:
        f.write(icondir + entry + png)


# ---------------------------------------------------------------------------
# Icône dans la zone de notification (barre des tâches)
# ---------------------------------------------------------------------------
WM_USER = 0x0400
WM_APP = 0x8000
WM_TRAYICON = WM_APP + 1

NIM_ADD = 0x00000000
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004

WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_QUIT = 0x0012

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x00000010

WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
    ctypes.c_size_t, ctypes.c_ssize_t,
)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", ctypes.c_wchar_p),
        ("lpszClassName", ctypes.c_wchar_p),
        ("hIconSm", wintypes.HICON),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", ctypes.c_size_t),
        ("lParam", ctypes.c_ssize_t),
        ("time", wintypes.DWORD),
        ("pt_x", wintypes.LONG),
        ("pt_y", wintypes.LONG),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
    ]


user32.RegisterClassExW.argtypes = [POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM

user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, ctypes.c_wchar_p, ctypes.c_wchar_p, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
]
user32.CreateWindowExW.restype = wintypes.HWND

user32.DefWindowProcW.argtypes = [
    wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t,
]
user32.DefWindowProcW.restype = ctypes.c_ssize_t

user32.GetMessageW.argtypes = [POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int

user32.TranslateMessage.argtypes = [POINTER(MSG)]
user32.TranslateMessage.restype = wintypes.BOOL

user32.DispatchMessageW.argtypes = [POINTER(MSG)]
user32.DispatchMessageW.restype = ctypes.c_ssize_t

user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
user32.PostMessageW.restype = wintypes.BOOL

user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL

user32.LoadImageW.argtypes = [
    wintypes.HINSTANCE, ctypes.c_wchar_p, wintypes.UINT, ctypes.c_int,
    ctypes.c_int, wintypes.UINT,
]
user32.LoadImageW.restype = wintypes.HANDLE

shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, POINTER(NOTIFYICONDATAW)]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL


class TrayIcon:
    """Petite icône de notification, pilotée depuis un thread dédié."""

    def __init__(self, icon_path, tip, on_left, on_right):
        self.on_left = on_left
        self.on_right = on_right
        self.ready = threading.Event()
        self._running = True
        self._hwnd = None
        self._wndproc = WNDPROC(self._wndproc_impl)
        self._thread = threading.Thread(
            target=self._run, args=(icon_path, tip), daemon=True
        )
        self._thread.start()

    def _wndproc_impl(self, hwnd, msg, wparam, lparam):
        if msg == WM_TRAYICON:
            if lparam in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                if self.on_left:
                    self.on_left()
            elif lparam == WM_RBUTTONUP:
                if self.on_right:
                    self.on_right()
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _run(self, icon_path, tip):
        hicon = user32.LoadImageW(None, icon_path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE)

        wc = WNDCLASSEXW()
        wc.cbSize = sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = kernel32.GetModuleHandleW(None)
        wc.lpszClassName = "PS5BatteryWidgetTray"
        user32.RegisterClassExW(byref(wc))

        hwnd = user32.CreateWindowExW(
            0, wc.lpszClassName, "tray", 0, 0, 0, 0, 0,
            None, None, wc.hInstance, None,
        )
        self._hwnd = hwnd

        nid = NOTIFYICONDATAW()
        nid.cbSize = sizeof(NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = hicon
        nid.szTip = tip
        added = shell32.Shell_NotifyIconW(NIM_ADD, byref(nid))
        self.ready.set()

        msg = MSG()
        while self._running:
            r = user32.GetMessageW(byref(msg), None, 0, 0)
            if r <= 0:
                break
            user32.TranslateMessage(byref(msg))
            user32.DispatchMessageW(byref(msg))

        shell32.Shell_NotifyIconW(NIM_DELETE, byref(nid))
        if hwnd:
            user32.DestroyWindow(hwnd)

    def stop(self):
        self._running = False
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_QUIT, 0, 0)


# ---------------------------------------------------------------------------
# Instance unique : relancer le script ré-affiche la fenêtre existante
# ---------------------------------------------------------------------------
SHOW_EVENT_NAME = "Local\\PS5BatteryWidgetShow"


def acquire_single_instance():
    """Renvoie (est_première_instance, handle_événement) pour l'instance unique."""
    evt = kernel32.CreateEventW(None, False, False, SHOW_EVENT_NAME)
    if not evt:
        return True, None
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        kernel32.SetEvent(evt)
        kernel32.CloseHandle(evt)
        return False, None
    return True, evt


# ---------------------------------------------------------------------------
# Interface graphique (tkinter)
# ---------------------------------------------------------------------------
import tkinter as tk
import tkinter.font as tkfont

try:
    import winreg
except ImportError:
    winreg = None

TRANS = "#ff00fe"          # couleur "transparente" (coins arrondis)
CARD_BG = "#171a21"
TITLE_COLOR = "#8a93a3"
STATUS_COLOR = "#8a93a3"

GREEN = "#30d158"
ORANGE = "#ff9f0a"
RED = "#ff453a"
BLUE = "#0a84ff"
GRAY = "#5a6270"

BASE_W = 260
BASE_H = 150
MIN_W = 170
MIN_H = 105
GRIP = 18

# Durée typique d'un palier de 10 % (manette tenue ~10 h). Sert uniquement
# à lisser l'affichage entre deux paliers ; elle s'ajuste toute seule.
DEFAULT_LEVEL_SECONDS = 3600.0

# Profil Discord affiché en cas de souci (manette non détectée, erreur...).
DISCORD_URL = "https://discord.com/users/809470888101543977"

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "PS5BatteryWidget"


def _autostart_cmd():
    script = os.path.abspath(__file__)
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if os.path.exists(pyw):
        return f'"{pyw}" "{script}"'
    return f'pyw "{script}"'


def autostart_is_enabled():
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_VALUE)
        return True
    except OSError:
        return False


def autostart_set(enable):
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enable:
                winreg.SetValueEx(k, RUN_VALUE, 0, winreg.REG_SZ, _autostart_cmd())
            else:
                try:
                    winreg.DeleteValue(k, RUN_VALUE)
                except OSError:
                    pass
        return True
    except OSError:
        return False


def rounded_rect_points(x1, y1, x2, y2, r, steps=12):
    """Coordonnées d'un rectangle à coins arrondis (liste plate de points)."""
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    pts = []

    def corner(cx, cy, a0):
        for i in range(steps + 1):
            a = a0 + (math.pi / 2) * (i / steps)
            pts.append(cx + r * math.cos(a))
            pts.append(cy + r * math.sin(a))

    corner(x1 + r, y1 + r, math.pi)
    corner(x2 - r, y1 + r, 1.5 * math.pi)
    corner(x2 - r, y2 - r, 0.0)
    corner(x1 + r, y2 - r, 0.5 * math.pi)
    return pts


class BatteryWidget:
    def __init__(self, state, show_event=None):
        self.state = state
        self.show_event = show_event
        self._was_connected = None
        self._disconnect_since = None
        self._auto_hide = True

        self.root = tk.Tk()
        self.root.title("Manette PS5 — Batterie")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", False)   # derrière les fenêtres par défaut
        self.root.configure(bg=TRANS)
        try:
            self.root.attributes("-transparentcolor", TRANS)
        except tk.TclError:
            pass

        self.canvas = tk.Canvas(
            self.root, bg=TRANS, highlightthickness=0, bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self.f_title = tkfont.Font(family="Segoe UI", size=11, weight="bold")
        self.f_big = tkfont.Font(family="Segoe UI", size=26, weight="bold")
        self.f_med = tkfont.Font(family="Segoe UI", size=14, weight="bold")
        self.f_small = tkfont.Font(family="Segoe UI", size=9)

        self._drag = None
        self._resize = None
        self._discord_hit = None       # zone cliquable du lien Discord
        self._hover_discord = False
        self._sparkle_phase = 0
        self._sparkle_job = None
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_motion)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", self.show_menu)
        self.canvas.bind("<Motion>", self.on_hover)
        self.canvas.bind("<Leave>", self.on_leave)
        self.canvas.bind("<Configure>", lambda e: self.draw())

        self._build_menu()

        self._load_geometry()
        self.draw()

        # Icône de notification (barre des tâches)
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".widget_ps5.ico")
        try:
            if not os.path.exists(icon_path):
                _make_battery_ico(icon_path)
        except Exception:
            icon_path = None

        self.tray = TrayIcon(
            icon_path,
            "Manette PS5 — batterie",
            on_left=self._on_tray_left,
            on_right=self._on_tray_right,
        )

        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.after(500, self.refresh)

    # --- menu ---
    def _build_menu(self):
        self.menu = tk.Menu(self.root, tearoff=0)
        self.topmost_var = tk.IntVar(value=0)
        self.menu.add_checkbutton(
            label="Toujours au premier plan",
            variable=self.topmost_var, onvalue=1, offvalue=0,
            command=self.toggle_topmost,
        )

        size_menu = tk.Menu(self.menu, tearoff=0)
        size_menu.add_command(label="Petit", command=lambda: self.set_size(200, 120))
        size_menu.add_command(label="Moyen", command=lambda: self.set_size(260, 150))
        size_menu.add_command(label="Grand", command=lambda: self.set_size(320, 185))
        self.menu.add_cascade(label="Taille", menu=size_menu)

        self.estimate_var = tk.IntVar(value=1)
        self.menu.add_checkbutton(
            label="Estimation à 1 %  (=)",
            variable=self.estimate_var, onvalue=1, offvalue=0,
            command=self.toggle_estimate,
        )

        self.autohide_var = tk.IntVar(value=1)
        self.menu.add_checkbutton(
            label="Masquer quand la manette s'éteint",
            variable=self.autohide_var, onvalue=1, offvalue=0,
            command=self.toggle_autohide,
        )

        self.autostart_var = tk.IntVar(value=1 if autostart_is_enabled() else 0)
        self.menu.add_checkbutton(
            label="Démarrer avec Windows",
            variable=self.autostart_var, onvalue=1, offvalue=0,
            command=self.toggle_autostart,
        )

        self.menu.add_separator()
        self.menu.add_command(label="Aide / Discord", command=self.open_discord)
        self.menu.add_separator()
        self.menu.add_command(label="Masquer", command=self.hide)
        self.menu.add_separator()
        self.menu.add_command(label="Quitter", command=self.quit)

    # --- déplacement / redimensionnement ---
    def on_press(self, e):
        if self._hit_discord(e.x, e.y):
            self.open_discord()
            return
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        if e.x >= w - GRIP and e.y >= h - GRIP:
            self._resize = (e.x_root, e.y_root, self.root.winfo_width(), self.root.winfo_height())
            self._drag = None
        else:
            self._resize = None
            self._drag = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y())

    def on_motion(self, e):
        if self._resize:
            dx = e.x_root - self._resize[0]
            dy = e.y_root - self._resize[1]
            w = max(MIN_W, self._resize[2] + dx)
            h = max(MIN_H, self._resize[3] + dy)
            self.root.geometry(f"{w}x{h}")
        elif self._drag:
            dx = e.x_root - self._drag[0]
            dy = e.y_root - self._drag[1]
            self.root.geometry(f"+{self._drag[2] + dx}+{self._drag[3] + dy}")

    def on_release(self, e):
        if self._drag or self._resize:
            self._save_geometry()
        self._drag = None
        self._resize = None

    # --- lien Discord (visible en cas de souci) ---
    def _hit_discord(self, x, y):
        b = self._discord_hit
        return bool(b) and b[0] <= x <= b[2] and b[1] <= y <= b[3]

    def open_discord(self):
        try:
            webbrowser.open(DISCORD_URL)
        except Exception:
            pass

    def on_hover(self, e):
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()

        over_discord = self._hit_discord(e.x, e.y)
        if over_discord != self._hover_discord:
            self._hover_discord = over_discord
            if over_discord:
                self._sparkle_phase = 0
                if self._sparkle_job is None:
                    self._sparkle_job = self.root.after(60, self._animate_sparkles)
            elif self._sparkle_job is not None:
                self.root.after_cancel(self._sparkle_job)
                self._sparkle_job = None
            self.draw()

        if over_discord:
            self.canvas.configure(cursor="hand2")
        elif e.x >= w - GRIP and e.y >= h - GRIP:
            self.canvas.configure(cursor="size_nw_se")
        else:
            self.canvas.configure(cursor="")

    def _animate_sparkles(self):
        self._sparkle_job = None
        if not self._hover_discord or not self._discord_hit:
            self._hover_discord = False
            return
        self._sparkle_phase = (self._sparkle_phase + 1) % 40
        self.draw()
        self._sparkle_job = self.root.after(80, self._animate_sparkles)

    def _stop_sparkles(self):
        self._hover_discord = False
        if self._sparkle_job is not None:
            try:
                self.root.after_cancel(self._sparkle_job)
            except Exception:
                pass
            self._sparkle_job = None

    def on_leave(self, e):
        """La souris quitte la fenêtre : on coupe les étincelles."""
        if self._hover_discord:
            self._stop_sparkles()
            self.draw()

    def set_size(self, w, h):
        self.root.geometry(f"{w}x{h}")
        self._save_geometry()

    # --- actions du menu / de la zone de notification ---
    def toggle_topmost(self):
        self.root.attributes("-topmost", bool(self.topmost_var.get()))

    def toggle_autohide(self):
        self._auto_hide = bool(self.autohide_var.get())

    def toggle_estimate(self):
        self.state.estimate = bool(self.estimate_var.get())
        self.draw()

    def toggle_autostart(self):
        autostart_set(bool(self.autostart_var.get()))

    def show(self):
        self.root.deiconify()
        self.root.lift()

    def hide(self):
        self._stop_sparkles()
        self.root.withdraw()

    def _on_tray_left(self):
        self.root.after(0, self._toggle_visibility)

    def _on_tray_right(self):
        self.root.after(0, self._popup_menu_at_cursor)

    def _toggle_visibility(self):
        if self.root.state() == "withdrawn":
            self.show()
        else:
            self.hide()

    def _popup_menu_at_cursor(self):
        self._stop_sparkles()
        self.draw()
        try:
            self.menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
        finally:
            self.menu.grab_release()

    def show_menu(self, e):
        # Clic droit : on arrête le scintillement du lien Discord avant
        # d'ouvrir le menu (sinon l'animation continue pendant le menu).
        self._stop_sparkles()
        self.draw()
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def quit(self):
        self._save_geometry()
        self.state.stop = True
        try:
            self.tray.stop()
        except Exception:
            pass
        self.root.destroy()

    # --- persistance de la position ---
    def _cfg_path(self):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), ".widget_ps5.cfg")

    def _load_geometry(self):
        try:
            with open(self._cfg_path(), "r") as f:
                parts = f.read().split()
                if len(parts) >= 2:
                    x, y = int(parts[0]), int(parts[1])
                    # Taille mémorisée (sinon taille de base) : la taille
                    # actuelle devient ainsi la taille de base au démarrage.
                    w = int(parts[2]) if len(parts) >= 4 else BASE_W
                    h = int(parts[3]) if len(parts) >= 4 else BASE_H
                    w = max(MIN_W, w)
                    h = max(MIN_H, h)
                    self.root.geometry(f"{w}x{h}+{x}+{y}")
                    return
        except Exception:
            pass
        self.root.geometry(
            f"{BASE_W}x{BASE_H}+{self.root.winfo_screenwidth() - BASE_W - 40}+60"
        )

    def _save_geometry(self):
        try:
            with open(self._cfg_path(), "w") as f:
                f.write(f"{self.root.winfo_x()} {self.root.winfo_y()} "
                        f"{self.root.winfo_width()} {self.root.winfo_height()}")
        except Exception:
            pass

    # --- rendu (mis à l'échelle de la taille de la fenêtre) ---
    def _scale(self):
        w = max(1, self.canvas.winfo_width())
        h = max(1, self.canvas.winfo_height())
        return w / BASE_W, h / BASE_H, min(w / BASE_W, h / BASE_H)

    def color_for(self, percent, status):
        if status == 0x1:
            return BLUE
        if status == 0x2:
            return GREEN
        if percent >= 50:
            return GREEN
        if percent >= 20:
            return ORANGE
        return RED

    def status_text(self, status, conn):
        if status == 0x1:
            base = "En charge"
        elif status == 0x2:
            base = "Chargée"
        elif status == 0x0:
            base = "Sur batterie"
        else:
            base = "État inconnu"
        return f"{base} · {conn}" if conn else base

    def draw(self):
        c = self.canvas
        sx, sy, s = self._scale()
        W = self.canvas.winfo_width()
        H = self.canvas.winfo_height()

        # tailles de police à l'échelle
        self.f_title.configure(size=max(8, round(11 * s)))
        self.f_big.configure(size=max(11, round(26 * s)))
        self.f_med.configure(size=max(9, round(14 * s)))
        self.f_small.configure(size=max(7, round(9 * s)))

        c.delete("all")
        self._discord_hit = None

        c.create_polygon(
            rounded_rect_points(0, 0, W, H, 18 * s),
            fill=CARD_BG, outline="",
        )

        connected, percent, status, conn, name = self.state.snapshot()

        c.create_text(18 * sx, 20 * sy, text="Manette PS5", anchor="w",
                      fill=TITLE_COLOR, font=self.f_title)

        if connected and percent is not None:
            color = self.color_for(percent, status)
            self.draw_battery(c, percent, status, color, sx, sy, s)
            # La manette n'envoie que des paliers de 10 % : entre deux
            # paliers, la valeur est une estimation (marquée « = »).
            approx = (bool(getattr(self.state, "estimate", False))
                      and status == 0x0 and percent < 100)
            value = f"={percent}%" if approx else f"{percent}%"
            c.create_text(172 * sx, 78 * sy, text=value, anchor="center",
                          fill=color, font=self.f_big)
            c.create_text(130 * sx, 128 * sy, text=self.status_text(status, conn),
                          anchor="center", fill=STATUS_COLOR, font=self.f_small)
        else:
            c.create_text(130 * sx, 64 * sy, text="Non connectée", anchor="center",
                          fill=GRAY, font=self.f_med)
            c.create_text(130 * sx, 88 * sy, text="Allume ta manette pour voir sa batterie",
                          anchor="center", fill=STATUS_COLOR, font=self.f_small)
            # Un souci ? Le profil Discord est proposé (scintille au survol).
            self.draw_discord(c, 130 * sx, 114 * sy)

        # Poignée de redimensionnement volontairement invisible :
        # la fonction reste active en tirant le coin inférieur droit.

    def draw_discord(self, c, cx, cy):
        """Lien vers le profil Discord, affiché quand il y a un souci."""
        hover = self._hover_discord
        color = "#7fd4ff" if hover else "#4a9bff"
        item = c.create_text(
            cx, cy, text="Un souci ?  Mon Discord", anchor="center",
            fill=color, font=self.f_small,
        )
        b = c.bbox(item)
        if not b:
            return
        # Zone cliquable un peu plus large que le texte.
        self._discord_hit = (b[0] - 6, b[1] - 4, b[2] + 6, b[3] + 4)

        uy = b[3] + 3
        c.create_line(b[0], uy, b[2], uy,
                      fill="#2f7bff" if hover else "#2b3a55", width=1)
        if not hover:
            return

        # Reflet qui balaie le soulignement.
        span = max(1, b[2] - b[0])
        pos = b[0] + span * (self._sparkle_phase / 40.0)
        c.create_line(max(b[0], pos - 14), uy, min(b[2], pos + 14), uy,
                      fill="#e6f6ff", width=1)

        # Petites étincelles animées autour du lien.
        sparks = (
            (-0.10, -1.05, 3.4, 0.00),
            (0.60, -1.15, 2.4, 0.35),
            (-0.16, 1.00, 2.6, 0.60),
            (0.92, 0.85, 3.0, 0.80),
            (1.05, -0.55, 2.2, 0.15),
        )
        hgt = max(1, b[3] - b[1])
        for fx, fy, r, ph in sparks:
            t = (self._sparkle_phase / 40.0 + ph) % 1.0
            k = 0.35 + 0.65 * abs(math.sin(t * math.pi))
            px = b[0] + span * fx
            py = cy + hgt * fy
            fill = "#ffffff" if t < 0.5 else "#8fd3ff"
            c.create_polygon(self._star_points(px, py, r * k),
                             fill=fill, outline="")

    @staticmethod
    def _star_points(cx, cy, r):
        pts = []
        for i in range(8):
            a = -math.pi / 2 + i * math.pi / 4
            rr = r if i % 2 == 0 else r * 0.28
            pts.extend((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        return pts

    def draw_battery(self, c, percent, status, color, sx, sy, s):
        bx1, by1, bx2, by2 = 26 * sx, 56 * sy, 96 * sx, 96 * sy
        c.create_polygon(
            rounded_rect_points(bx1, by1, bx2, by2, 7 * s),
            fill="", outline=color, width=max(1, round(2 * s)),
        )
        c.create_rectangle(bx2, by1 + 12 * sy, bx2 + 6 * sx, by2 - 12 * sy,
                           fill=color, outline=color)
        inset = 4 * s
        avail = (bx2 - bx1) - 2 * inset
        fill_w = avail * (percent / 100.0)
        if fill_w > 1:
            c.create_rectangle(bx1 + inset, by1 + inset,
                               bx1 + inset + fill_w, by2 - inset,
                               fill=color, outline="")
        if status == 0x1:
            self.draw_bolt(c, (bx1 + bx2) / 2, (by1 + by2) / 2, s)

    def draw_bolt(self, c, cx, cy, s):
        pts = [
            cx - 2 * s, cy - 16 * s,
            cx - 10 * s, cy + 2 * s,
            cx - 1 * s, cy + 2 * s,
            cx - 5 * s, cy + 16 * s,
            cx + 9 * s, cy - 2 * s,
            cx + 1 * s, cy - 2 * s,
        ]
        c.create_polygon(pts, fill="#ffffff", outline="")

    # --- boucle de rafraîchissement + apparition/disparition auto ---
    def refresh(self):
        if self.state.stop:
            return

        # Relance du script -> on ré-affiche la fenêtre.
        if self.show_event is not None:
            if kernel32.WaitForSingleObject(self.show_event, 0) == WAIT_OBJECT_0:
                self.show()

        connected = self.state.connected
        if self._was_connected is not None and connected != self._was_connected:
            if connected:
                self.show()
                self._disconnect_since = None
            else:
                self._disconnect_since = time.time()
        self._was_connected = connected

        # Masquage auto après déconnexion (délai de 3 s).
        if (self._auto_hide and self._disconnect_since is not None
                and time.time() - self._disconnect_since > 3.0
                and not self.state.connected):
            self.hide()
            self._disconnect_since = None

        self.draw()
        self.root.after(500, self.refresh)

    def run(self):
        self.root.mainloop()


# ---------------------------------------------------------------------------
# Modes CLI
# ---------------------------------------------------------------------------
def run_once():
    res = find_dualsense()
    if res is None:
        print("Aucune manette PS5 détectée.")
        return 1

    handle, name = res
    try:
        parsed = read_once(handle, 4.0)
    finally:
        kernel32.CloseHandle(handle)

    if parsed is None:
        print(f"{name} détectée, mais lecture impossible. "
              f"(Appuie sur un bouton de la manette et réessaie.)")
        return 1

    percent, status, conn = parsed
    labels = {0x0: "décharge", 0x1: "charge", 0x2: "pleine"}
    print(f"{name} ({conn}) : {percent}% — {labels.get(status, 'état 0x%X' % status)}")
    return 0


def run_list():
    found = False
    for _path, vid, pid in iter_hid_devices():
        if vid == SONY_VID:
            name = DUALSENSE_PIDS.get(pid, f"PID 0x{pid:04X}")
            print(f"VID 0x{vid:04X}  PID 0x{pid:04X}  ->  {name}")
            found = True
    if not found:
        print("Aucun périphérique Sony (0x054C) détecté.")
        return 1
    return 0


def run_gui():
    is_first, show_event = acquire_single_instance()
    if not is_first:
        print("Le widget est déjà en cours d'exécution.")
        return 0

    state = State()
    t = threading.Thread(target=reader_thread, args=(state,), daemon=True)
    t.start()
    app = BatteryWidget(state, show_event=show_event)
    app.run()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

    if "--once" in sys.argv:
        return run_once()
    if "--list" in sys.argv:
        return run_list()
    return run_gui()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:
        try:
            import tkinter as _tk
            import tkinter.messagebox as _mb
            _root = _tk.Tk()
            _root.withdraw()
            _mb.showerror(
                "Widget batterie PS5",
                "Impossible de démarrer le widget :\n\n" + repr(exc),
            )
            _root.destroy()
        except Exception:
            import traceback
            log = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "erreur.log"
            )
            with open(log, "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
        raise
