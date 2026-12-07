//! Небольшой HTML-токенизатор для безопасного чтения HTML-фрагментов редактора.
//! Это не браузерный HTML5-парсер: он сохраняет текст и границы тегов, но
//! намеренно не выполняет скрипты, CSS или внешние ресурсы.

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Token {
    Start { name: String, attrs: Vec<(String, String)>, self_closing: bool },
    End(String),
    Text(String),
}

pub fn tokenize(input: &str) -> Vec<Token> {
    let mut tokens = Vec::new();
    let mut rest = input;
    while !rest.is_empty() {
        if let Some(after) = rest.strip_prefix("<!--") {
            if let Some(end) = after.find("-->") { rest = &after[end + 3..]; continue; }
            break;
        }
        if rest.starts_with("<!") || rest.starts_with("<?") {
            if let Some(end) = rest.find('>') { rest = &rest[end + 1..]; continue; }
        }
        if rest.starts_with('<') {
            if let Some(end) = find_tag_end(rest) {
                let raw = &rest[1..end];
                rest = &rest[end + 1..];
                if let Some(token) = parse_tag(raw) {
                    let skip_style = matches!(&token, Token::Start { name, self_closing: false, .. } if name == "style" || name == "script");
                    let closing_name = match &token { Token::Start { name, .. } if skip_style => Some(name.clone()), _ => None };
                    tokens.push(token);
                    if let Some(name) = closing_name {
                        let lower = rest.to_ascii_lowercase();
                        let needle = format!("</{name}");
                        if let Some(pos) = lower.find(&needle) {
                            rest = &rest[pos..];
                        } else { rest = ""; }
                    }
                } else {
                    tokens.push(Token::Text("<".to_string()));
                }
                continue;
            }
            // Символ '<' без корректного завершённого тега — обычный текст.
            let next = rest[1..].find('<').map(|offset| offset + 1).unwrap_or(rest.len());
            tokens.push(Token::Text(rest[..next].to_string()));
            rest = &rest[next..];
            continue;
        }
        let next = rest.find('<').unwrap_or(rest.len());
        let text = decode_entities(&rest[..next]);
        if !text.is_empty() { tokens.push(Token::Text(text)); }
        rest = &rest[next..];
    }
    tokens
}

fn find_tag_end(input: &str) -> Option<usize> {
    let mut quote = None;
    for (index, ch) in input.char_indices().skip(1) {
        match (quote, ch) {
            (Some(q), c) if q == c => quote = None,
            (None, '\'' | '"') => quote = Some(ch),
            (None, '>') => return Some(index),
            _ => {}
        }
    }
    None
}

fn parse_tag(raw: &str) -> Option<Token> {
    let raw = raw.trim();
    if raw.is_empty() { return None; }
    if let Some(name) = raw.strip_prefix('/') {
        let name = name.split_whitespace().next()?.to_ascii_lowercase();
        return Some(Token::End(name));
    }
    if raw.starts_with('!') || raw.starts_with('?') { return None; }
    let self_closing = raw.ends_with('/');
    let raw = raw.strip_suffix('/').unwrap_or(raw).trim_end();
    let name_end = raw.find(char::is_whitespace).unwrap_or(raw.len());
    let name = raw[..name_end].to_ascii_lowercase();
    if name.is_empty() { return None; }
    let attrs = parse_attrs(&raw[name_end..]);
    Some(Token::Start { name, attrs, self_closing })
}

fn parse_attrs(mut input: &str) -> Vec<(String, String)> {
    let mut attrs = Vec::new();
    while !input.trim_start().is_empty() {
        input = input.trim_start();
        let end = input.find(|c: char| c.is_whitespace() || c == '=').unwrap_or(input.len());
        if end == 0 { input = &input[1..]; continue; }
        let name = input[..end].to_ascii_lowercase();
        input = &input[end..];
        input = input.trim_start();
        let mut value = String::new();
        if let Some(after_eq) = input.strip_prefix('=') {
            input = after_eq.trim_start();
            if let Some(quote) = input.chars().next().filter(|c| *c == '\'' || *c == '"') {
                input = &input[quote.len_utf8()..];
                if let Some(end) = input.find(quote) { value = decode_entities(&input[..end]); input = &input[end + quote.len_utf8()..]; }
                else { value = decode_entities(input); input = ""; }
            } else {
                let end = input.find(char::is_whitespace).unwrap_or(input.len());
                value = decode_entities(&input[..end]);
                input = &input[end..];
            }
        }
        attrs.push((name, value));
    }
    attrs
}

pub fn decode_entities(input: &str) -> String {
    let mut output = String::with_capacity(input.len());
    let mut rest = input;
    while let Some(pos) = rest.find('&') {
        output.push_str(&rest[..pos]);
        rest = &rest[pos + 1..];
        let Some(end) = rest.find(';') else { output.push('&'); continue; };
        let entity = &rest[..end];
        let decoded = match entity {
            "amp" => Some('&'), "lt" => Some('<'), "gt" => Some('>'),
            "quot" => Some('"'), "apos" => Some('\''), "nbsp" => Some('\u{a0}'),
            _ if entity.starts_with("#x") || entity.starts_with("#X") => u32::from_str_radix(&entity[2..], 16).ok().and_then(char::from_u32),
            _ if entity.starts_with('#') => entity[1..].parse::<u32>().ok().and_then(char::from_u32),
            _ => None,
        };
        if let Some(ch) = decoded { output.push(ch); }
        else { output.push('&'); output.push_str(entity); output.push(';'); }
        rest = &rest[end + 1..];
    }
    output.push_str(rest);
    output
}

pub fn escape_text(input: &str) -> String {
    input.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

pub fn escape_attr(input: &str) -> String {
    escape_text(input).replace('"', "&quot;").replace('\'', "&#39;")
}

pub fn parse_css(input: &str) -> Vec<(String, String)> {
    input.split(';').filter_map(|declaration| {
        let (name, value) = declaration.split_once(':')?;
        let name = name.trim().to_ascii_lowercase();
        let value = value.trim();
        if name.is_empty() || value.is_empty() { None } else { Some((name, value.to_string())) }
    }).collect()
}
