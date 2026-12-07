//! Независимая от GUI модель позиции курсора и выделения текста.

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct TextPosition {
    pub paragraph: usize,
    pub offset: usize,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct TextSelection {
    pub anchor: TextPosition,
    pub focus: TextPosition,
}

impl TextSelection {
    pub fn is_collapsed(&self) -> bool { self.anchor == self.focus }

    pub fn ordered(&self) -> (TextPosition, TextPosition) {
        if compare_positions(self.anchor, self.focus).is_gt() {
            (self.focus, self.anchor)
        } else {
            (self.anchor, self.focus)
        }
    }
}

pub fn compare_positions(a: TextPosition, b: TextPosition) -> std::cmp::Ordering {
    a.paragraph.cmp(&b.paragraph).then_with(|| a.offset.cmp(&b.offset))
}

/// Ограничивает позицию существующим текстом документа.
pub fn clamp_position(position: TextPosition, paragraph_lengths: &[usize]) -> TextPosition {
    if paragraph_lengths.is_empty() { return TextPosition::default(); }
    let paragraph = position.paragraph.min(paragraph_lengths.len() - 1);
    TextPosition { paragraph, offset: position.offset.min(paragraph_lengths[paragraph]) }
}

/// Смещает курсор на одну позицию по символам, переходя между абзацами.
pub fn move_horizontal(position: TextPosition, forward: bool, paragraph_lengths: &[usize]) -> TextPosition {
    let position = clamp_position(position, paragraph_lengths);
    if forward {
        if position.offset < paragraph_lengths[position.paragraph] {
            TextPosition { offset: position.offset + 1, ..position }
        } else if position.paragraph + 1 < paragraph_lengths.len() {
            TextPosition { paragraph: position.paragraph + 1, offset: 0 }
        } else { position }
    } else if position.offset > 0 {
        TextPosition { offset: position.offset - 1, ..position }
    } else if position.paragraph > 0 {
        let paragraph = position.paragraph - 1;
        TextPosition { paragraph, offset: paragraph_lengths[paragraph] }
    } else { position }
}

/// Возвращает диапазон выделения в форме полуоткрытого интервала.
pub fn normalized_selection(selection: TextSelection) -> (TextPosition, TextPosition) {
    selection.ordered()
}
