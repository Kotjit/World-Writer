//! Геометрические типы карты и преобразования координат маркеров.

#[derive(Debug, Clone, Copy, PartialEq, Default)]
pub struct Point {
    pub x: f64,
    pub y: f64,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct MapViewport {
    pub origin: Point,
    pub zoom: f64,
    pub width: f64,
    pub height: f64,
}

impl Default for MapViewport {
    fn default() -> Self {
        Self { origin: Point::default(), zoom: 1.0, width: 0.0, height: 0.0 }
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct MapMarker {
    pub id: i64,
    pub name: String,
    pub description: String,
    /// Координаты в системе изображения карты, не в экранных пикселях.
    pub position: Point,
    pub color: String,
    pub linked_object_id: Option<i64>,
}

impl Default for MapMarker {
    fn default() -> Self {
        Self {
            id: 0,
            name: String::new(),
            description: String::new(),
            position: Point::default(),
            color: "#4D5134".to_string(),
            linked_object_id: None,
        }
    }
}

impl MapViewport {
    pub fn valid_zoom(&self) -> f64 {
        if self.zoom.is_finite() { self.zoom.clamp(0.05, 16.0) } else { 1.0 }
    }

    /// Преобразует координату карты в экранную.
    pub fn map_to_screen(&self, point: Point) -> Point {
        let zoom = self.valid_zoom();
        Point { x: (point.x - self.origin.x) * zoom, y: (point.y - self.origin.y) * zoom }
    }

    /// Преобразует экранную координату обратно в координату карты.
    pub fn screen_to_map(&self, point: Point) -> Point {
        let zoom = self.valid_zoom();
        Point { x: point.x / zoom + self.origin.x, y: point.y / zoom + self.origin.y }
    }

    /// Изменяет масштаб относительно точки курсора, сохраняя под ней ту же точку карты.
    pub fn zoom_at(&mut self, screen_point: Point, factor: f64) {
        let before = self.screen_to_map(screen_point);
        let current = self.valid_zoom();
        let next = if factor.is_finite() && factor > 0.0 { (current * factor).clamp(0.05, 16.0) } else { current };
        self.zoom = next;
        self.origin = Point {
            x: before.x - screen_point.x / next,
            y: before.y - screen_point.y / next,
        };
    }

    /// Сдвигает вид на указанное количество экранных пикселей.
    pub fn pan_screen(&mut self, delta: Point) {
        let zoom = self.valid_zoom();
        self.origin.x -= delta.x / zoom;
        self.origin.y -= delta.y / zoom;
    }

    pub fn fit_image(&mut self, image_width: f64, image_height: f64, padding: f64) {
        if image_width <= 0.0 || image_height <= 0.0 || self.width <= 0.0 || self.height <= 0.0 { return; }
        let available_width = (self.width - padding.max(0.0) * 2.0).max(1.0);
        let available_height = (self.height - padding.max(0.0) * 2.0).max(1.0);
        self.zoom = (available_width / image_width).min(available_height / image_height).clamp(0.05, 16.0);
        self.origin = Point {
            x: (image_width - self.width / self.zoom) / 2.0,
            y: (image_height - self.height / self.zoom) / 2.0,
        };
    }
}

impl MapMarker {
    pub fn screen_position(&self, viewport: &MapViewport) -> Point {
        viewport.map_to_screen(self.position)
    }
}
