"""Playlist Manager — drag-drop reordering, shuffle, repeat, audio overlay."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from app.database.models import PlaylistMode
from app.database.repositories import (
    add_playlist_item, get_or_create_default_playlist, list_channels,
    list_playlist_items, remove_playlist_item, reorder_playlist, set_playlist_mode,
)
from app.services.playlist_service import (
    AUDIO_EXTS, VIDEO_EXTS, is_media, probe_duration,
)
from app.ui.components.cards import Card
from app.ui.components.page import Page


class _MediaList(QListWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setAlternatingRowColors(True)


class PlaylistsPage(Page):
    title = "Playlists"
    description = "Drag, drop, and order video + audio media for each channel."

    def build_ui(self, layout: QVBoxLayout) -> None:
        # Channel picker row
        top = QHBoxLayout()
        top.addWidget(QLabel("Channel:"))
        self.channel_picker = QComboBox()
        self.channel_picker.currentIndexChanged.connect(self._on_channel_changed)
        top.addWidget(self.channel_picker, 1)

        self.mode_picker = QComboBox()
        for m in PlaylistMode:
            self.mode_picker.addItem(m.value.replace("_", " ").title(), m)
        self.mode_picker.currentIndexChanged.connect(self._on_mode_changed)
        top.addWidget(QLabel("Mode:"))
        top.addWidget(self.mode_picker)
        layout.addLayout(top)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_video_panel())
        splitter.addWidget(self._build_audio_panel())
        layout.addWidget(splitter, 1)

        self._reload_channels()

    def _reload_channels(self) -> None:
        self.channel_picker.blockSignals(True)
        self.channel_picker.clear()
        for ch in list_channels():
            self.channel_picker.addItem(ch.name, ch.id)
        self.channel_picker.blockSignals(False)
        if self.channel_picker.count():
            self._refresh()

    def on_show(self) -> None:
        self._reload_channels()

    def _build_video_panel(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(16, 16, 16, 16); v.setSpacing(10)
        v.addWidget(self._panel_title("VIDEO PLAYLIST"))

        controls = QHBoxLayout()
        add_btn = QPushButton("＋  Add Media")
        add_btn.setObjectName("primary")
        add_btn.clicked.connect(self._add_video)
        add_dir_btn = QPushButton("＋  Add Folder")
        add_dir_btn.clicked.connect(self._add_video_folder)
        rm_btn = QPushButton("Remove")
        rm_btn.setObjectName("danger")
        rm_btn.clicked.connect(lambda: self._remove(self.video_list))
        controls.addWidget(add_btn)
        controls.addWidget(add_dir_btn)
        controls.addWidget(rm_btn)
        controls.addStretch(1)
        v.addLayout(controls)

        self.video_list = _MediaList()
        self.video_list.model().rowsMoved.connect(lambda *_: self._persist_video_order())
        v.addWidget(self.video_list, 1)
        return card

    def _build_audio_panel(self) -> Card:
        card = Card()
        v = QVBoxLayout(card); v.setContentsMargins(16, 16, 16, 16); v.setSpacing(10)
        v.addWidget(self._panel_title("AUDIO OVERLAY (OPTIONAL)"))

        controls = QHBoxLayout()
        add_btn = QPushButton("＋  Add Audio")
        add_btn.setObjectName("primary")
        add_btn.clicked.connect(self._add_audio)
        rm_btn = QPushButton("Remove")
        rm_btn.setObjectName("danger")
        rm_btn.clicked.connect(lambda: self._remove(self.audio_list))
        controls.addWidget(add_btn)
        controls.addWidget(rm_btn)
        controls.addStretch(1)
        v.addLayout(controls)

        self.audio_list = _MediaList()
        self.audio_list.model().rowsMoved.connect(lambda *_: self._persist_audio_order())
        v.addWidget(self.audio_list, 1)
        return card

    def _panel_title(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("color:#9090c0; font-size:11px; letter-spacing:.16em; font-weight:700;")
        return lbl

    def _current_channel_id(self) -> int | None:
        cid = self.channel_picker.currentData()
        return int(cid) if cid is not None else None

    def _refresh(self) -> None:
        self.video_list.clear()
        self.audio_list.clear()
        cid = self._current_channel_id()
        if cid is None:
            return
        video_pl = get_or_create_default_playlist(cid, audio=False)
        audio_pl = get_or_create_default_playlist(cid, audio=True)
        # set mode picker
        for i in range(self.mode_picker.count()):
            if self.mode_picker.itemData(i) == video_pl.mode:
                self.mode_picker.setCurrentIndex(i)
                break
        for item in list_playlist_items(video_pl.id):
            li = QListWidgetItem(self._format_item(item.media_path, item.duration_seconds))
            li.setData(Qt.UserRole, item.id)
            self.video_list.addItem(li)
        for item in list_playlist_items(audio_pl.id):
            li = QListWidgetItem(self._format_item(item.media_path, item.duration_seconds))
            li.setData(Qt.UserRole, item.id)
            self.audio_list.addItem(li)

    def _format_item(self, path: str, duration: float | None) -> str:
        name = Path(path).name
        if duration:
            return f"{name}    ({_format_seconds(duration)})"
        return name

    def _on_channel_changed(self) -> None:
        self._refresh()

    def _on_mode_changed(self) -> None:
        cid = self._current_channel_id()
        if cid is None:
            return
        pl = get_or_create_default_playlist(cid, audio=False)
        set_playlist_mode(pl.id, self.mode_picker.currentData())

    def _add_video(self) -> None:
        cid = self._current_channel_id()
        if cid is None:
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select video files", "",
            "Video files (" + " ".join("*" + e for e in VIDEO_EXTS) + ");;All files (*.*)",
        )
        if not paths:
            return
        pl = get_or_create_default_playlist(cid, audio=False)
        for p in paths:
            add_playlist_item(pl.id, p, duration_seconds=probe_duration(p))
        self._refresh()

    def _add_video_folder(self) -> None:
        cid = self._current_channel_id()
        if cid is None:
            return
        path = QFileDialog.getExistingDirectory(self, "Select folder containing videos")
        if not path:
            return
        pl = get_or_create_default_playlist(cid, audio=False)
        for f in sorted(Path(path).iterdir()):
            if f.is_file() and f.suffix.lower() in VIDEO_EXTS:
                add_playlist_item(pl.id, str(f), duration_seconds=probe_duration(str(f)))
        self._refresh()

    def _add_audio(self) -> None:
        cid = self._current_channel_id()
        if cid is None:
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select audio files", "",
            "Audio files (" + " ".join("*" + e for e in AUDIO_EXTS) + ");;All files (*.*)",
        )
        if not paths:
            return
        pl = get_or_create_default_playlist(cid, audio=True)
        for p in paths:
            add_playlist_item(pl.id, p, duration_seconds=probe_duration(p))
        self._refresh()

    def _remove(self, lst: _MediaList) -> None:
        for item in lst.selectedItems():
            iid = item.data(Qt.UserRole)
            if iid is not None:
                remove_playlist_item(int(iid))
        self._refresh()

    def _persist_video_order(self) -> None:
        cid = self._current_channel_id()
        if cid is None:
            return
        pl = get_or_create_default_playlist(cid, audio=False)
        ordered_ids = [self.video_list.item(i).data(Qt.UserRole) for i in range(self.video_list.count())]
        reorder_playlist(pl.id, [int(i) for i in ordered_ids if i is not None])

    def _persist_audio_order(self) -> None:
        cid = self._current_channel_id()
        if cid is None:
            return
        pl = get_or_create_default_playlist(cid, audio=True)
        ordered_ids = [self.audio_list.item(i).data(Qt.UserRole) for i in range(self.audio_list.count())]
        reorder_playlist(pl.id, [int(i) for i in ordered_ids if i is not None])


def _format_seconds(secs: float) -> str:
    secs = int(secs)
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"
