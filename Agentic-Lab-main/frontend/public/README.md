# SciTown Asset Layout

主地图和资源整理如下：

- `maps/`: Tiled 主地图文件。
- `tilesets/`: Tiled 外部图块集 `.tsx`，按场景类型分组。
- `assets/`: 图块集使用的图片素材，路径由 `.tsx` 引用。
- `exports/`: 导出的预览图或静态输出。
- `frontend/`: 地图预览前端。
- `agent/`: 存放人物信息，精灵图等。

主地图入口是 `maps/scitown.tmx`
