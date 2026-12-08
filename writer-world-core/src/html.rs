//! Небольшой терпимый HTML-токенизатор: достаточно для HTML от Qt (`toHtml`)
//! и для HTML прежних версий редактора. Не строит дерево и не проверяет вложенность.

#[derive(Debug, Clone, PartialEq)]
pub enum Token {
    /// Текст с уже раскодированными сущностями.
    Text(String),
    Start {
        name: String,
        attrs: Vec<(String, String)>,
        self_closing: bool,
    },
    End(String),
}

const VOID: [&str; 11] = [
    "br", "img", "hr", "meta", "link", "input", "wbr", "col", "area", "base", "source",
];

pub fn is_void(name: &str) -> bool {
    VOID.contains(&name)
}

pub fn attr<'a>(attrs: &'a [(String, String)], name: &str) -> Option<&'a str> {
    attrs.iter().find(|(key, _)| key == name).map(|(_, value)| value.as_str())
}

pub fn tokenize(src: &str) -> Vec<Token> {
    let bytes = src.as_bytes();
    let lower = src.to_ascii_lowercase(); // длина и смещения байтов не меняются
    let len = bytes.len();
    let mut tokens = Vec::new();
    let mut i = 0;
    while i < len {
        if bytes[i] == b'<' {
            if src[i..].starts_with("<!--") {
                i = match src[i + 4..].find("-->") {
                    Some(p) => i + 4 + p + 3,
                    None => len,
                };
                continue;
            }
            if src[i..].starts_with("<!") || src[i..].starts_with("<?") {
                i = match src[i..].find('>') {
                    Some(p) => i + p + 1,
                    None => len,
                };
                continue;
            }
            if src[i..].starts_with("</") {
                let end = match src[i..].find('>') {
                    Some(p) => i + p,
                    None => len,
                };
                let name = src[i + 2..end].trim().to_ascii_lowercase();
                if !name.is_empty() {
                    tokens.push(Token::End(name));
                }
                i = (end + 1).min(len);
                continue;
            }
            if i + 1 < len && bytes[i + 1].is_ascii_alphabetic() {
                let (name, attrs, explicit_self_closing, next) = parse_start_tag(src, i);
                i = next;
                let self_closing = explicit_self_closing || is_void(&name);
                let raw_text = !self_closing && (name == "style" || name == "script");
                let closing = format!("</{name}");
                tokens.push(Token::Start { name, attrs, self_closing });
                if raw_text {
                    // Содержимое style/script не нужно: пропускаем до закрывающего тега.
                    i = match lower[i..].find(&closing) {
                        Some(p) => i + p,
                        None => len,
                    };
                }
                continue;
            }
        }
        // Обычный текст (или одиночный «<», не начинающий тег).
        let from = if bytes[i] == b'<' { i + 1 } else { i };
        let end = match src[from..].find('<') {
            Some(p) => from + p,
            None => len,
        };
        tokens.push(Token::Text(decode_entities(&src[i..end])));
        i = end;
    }
    tokens
}

fn parse_start_tag(src: &str, start: usize) -> (String, Vec<(String, String)>, bool, usize) {
    let bytes = src.as_bytes();
    let len = bytes.len();
    let mut i = start + 1;
    let name_start = i;
    while i < len && !bytes[i].is_ascii_whitespace() && bytes[i] != b'/' && bytes[i] != b'>' {
        i += 1;
    }
    let name = src[name_start..i].to_ascii_lowercase();
    let mut attrs: Vec<(String, String)> = Vec::new();
    let mut self_closing = false;
    loop {
        while i < len && bytes[i].is_ascii_whitespace() {
            i += 1;
        }
        if i >= len {
            break;
        }
        if bytes[i] == b'>' {
            i += 1;
            break;
        }
        if bytes[i] == b'/' {
            if i + 1 < len && bytes[i + 1] == b'>' {
                self_closing = true;
                i += 2;
                break;
            }
            i += 1;
            continue;
        }
        let key_start = i;
        while i < len
            && !bytes[i].is_ascii_whitespace()
            && bytes[i] != b'='
            && bytes[i] != b'>'
            && bytes[i] != b'/'
        {
            i += 1;
        }
        let key = src[key_start..i].to_ascii_lowercase();
        while i < len && bytes[i].is_ascii_whitespace() {
            i += 1;
        }
        let mut value = String::new();
        if i < len && bytes[i] == b'=' {
            i += 1;
            while i < len && bytes[i].is_ascii_whitespace() {
                i += 1;
            }
            if i < len && (bytes[i] == b'"' || bytes[i] == b'\'') {
                let quote = bytes[i];
                i += 1;
                let value_start = i;
                while i < len && bytes[i] != quote {
                    i += 1;
                }
                value = decode_entities(&src[value_start..i]);
                if i < len {
                    i += 1;
                }
            } else {
                let value_start = i;
                while i < len && !bytes[i].is_ascii_whitespace() && bytes[i] != b'>' {
                    i += 1;
                }
                value = decode_entities(&src[value_start..i]);
            }
        }
        if !key.is_empty() {
            attrs.push((key, value));
        }
    }
    (name, attrs, self_closing, i)
}

pub fn decode_entities(s: &str) -> String {
    if !s.contains('&') {
        return s.to_string();
    }
    let mut out = String::with_capacity(s.len());
    let mut rest = s;
    while let Some(pos) = rest.find('&') {
        out.push_str(&rest[..pos]);
        let after = &rest[pos + 1..];
        let window_end = after.char_indices().nth(12).map_or(after.len(), |(idx, _)| idx);
        let decoded = after[..window_end].find(';').and_then(|semi| {
            decode_entity(&after[..semi]).map(|c| (c, semi))
        });
        match decoded {
            Some((c, semi)) => {
                out.push(c);
                rest = &after[semi + 1..];
            }
            None => {
                out.push('&');
                rest = after;
            }
        }
    }
    out.push_str(rest);
    out
}

fn decode_entity(name: &str) -> Option<char> {
    if let Some(number) = name.strip_prefix('#') {
        let code = if let Some(hex) = number.strip_prefix('x').or_else(|| number.strip_prefix('X')) {
            u32::from_str_radix(hex, 16).ok()?
        } else {
            number.parse::<u32>().ok()?
        };
        return char::from_u32(code);
    }
    Some(match name {
        "amp" => '&',
        "lt" => '<',
        "gt" => '>',
        "quot" => '"',
        "apos" => '\'',
        "nbsp" => '\u{a0}',
        "laquo" => '«',
        "raquo" => '»',
        "mdash" => '—',
        "ndash" => '–',
        "hellip" => '…',
        "copy" => '©',
        _ => return None,
    })
}

pub fn escape_text(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for c in s.chars() {
        match c {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '\u{a0}' => out.push_str("&nbsp;"),
            other => out.push(other),
        }
    }
    out
}

pub fn escape_attr(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for c in s.chars() {
        match c {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            other => out.push(other),
        }
    }
    out
}

/// Разбирает содержимое атрибута `style` в пары (свойство в нижнем регистре, значение).
pub fn parse_css(style: &str) -> Vec<(String, String)> {
    style
        .split(';')
        .filter_map(|declaration| {
            let (key, value) = declaration.split_once(':')?;
            let key = key.trim().to_ascii_lowercase();
            if key.is_empty() {
                None
            } else {
                Some((key, value.trim().to_string()))
            }
        })
        .collect()
}
