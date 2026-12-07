//! Доступ к SQLite-файлу проекта.
//!
//! Важно: этот слой не создаёт и не мигрирует таблицы автоматически. Схема
//! `.storyproj` должна оставаться совместимой с Python-версией, поэтому любые
//! изменения структуры БД допустимы только после сверки с исходной схемой.

use std::path::Path;
use rusqlite::{Connection, OpenFlags};

use crate::error::{Error, Result};

pub struct ProjectDatabase {
    connection: Connection,
}

impl ProjectDatabase {
    /// Открывает существующий проект для чтения и записи, не изменяя его схему.
    pub fn open(path: impl AsRef<Path>) -> Result<Self> {
        let connection = Connection::open_with_flags(
            path,
            OpenFlags::SQLITE_OPEN_READ_WRITE | OpenFlags::SQLITE_OPEN_NO_MUTEX,
        )?;
        connection.execute_batch("PRAGMA foreign_keys = ON;")?;
        Ok(Self { connection })
    }

    /// Открывает существующий проект только для чтения.
    pub fn open_read_only(path: impl AsRef<Path>) -> Result<Self> {
        let connection = Connection::open_with_flags(
            path,
            OpenFlags::SQLITE_OPEN_READ_ONLY | OpenFlags::SQLITE_OPEN_NO_MUTEX,
        )?;
        connection.execute_batch("PRAGMA foreign_keys = ON;")?;
        Ok(Self { connection })
    }

    /// Создаёт оболочку вокруг уже открытого SQLite-соединения.
    pub fn from_connection(connection: Connection) -> Result<Self> {
        connection.execute_batch("PRAGMA foreign_keys = ON;")?;
        Ok(Self { connection })
    }

    pub fn connection(&self) -> &Connection {
        &self.connection
    }

    pub fn connection_mut(&mut self) -> &mut Connection {
        &mut self.connection
    }

    /// Проверяет, что файл является доступной SQLite-базой.
    pub fn integrity_check(&self) -> Result<()> {
        let result: String = self.connection.query_row("PRAGMA quick_check(1)", [], |row| row.get(0))?;
        if result.eq_ignore_ascii_case("ok") { Ok(()) }
        else { Err(Error::validation(format!("SQLite integrity check failed: {result}"))) }
    }

    /// Список таблиц и представлений, без предположений об их структуре.
    pub fn schema_objects(&self) -> Result<Vec<(String, String)>> {
        let mut statement = self.connection.prepare(
            "SELECT type, name FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' ORDER BY type, name",
        )?;
        let rows = statement.query_map([], |row| Ok((row.get(0)?, row.get(1)?)))?;
        let mut objects = Vec::new();
        for row in rows { objects.push(row?); }
        Ok(objects)
    }

    /// Проверяет наличие таблицы с точным именем.
    pub fn has_table(&self, table_name: &str) -> Result<bool> {
        let exists: bool = self.connection.query_row(
            "SELECT EXISTS(SELECT 1 FROM sqlite_master WHERE type='table' AND name=?1)",
            [table_name],
            |row| row.get(0),
        )?;
        Ok(exists)
    }
}
