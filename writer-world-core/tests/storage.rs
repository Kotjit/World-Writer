use rusqlite::Connection;
use writer_world_core::storage::ProjectDatabase;

#[test]
fn database_wrapper_does_not_create_or_migrate_tables() {
    let connection = Connection::open_in_memory().unwrap();
    connection.execute_batch("CREATE TABLE legacy_project_data(id INTEGER PRIMARY KEY, payload TEXT NOT NULL);").unwrap();
    let database = ProjectDatabase::from_connection(connection).unwrap();
    assert!(database.has_table("legacy_project_data").unwrap());
    assert_eq!(database.schema_objects().unwrap(), vec![("table".to_string(), "legacy_project_data".to_string())]);
}

#[test]
fn integrity_check_accepts_a_valid_database() {
    let database = ProjectDatabase::from_connection(Connection::open_in_memory().unwrap()).unwrap();
    assert!(database.integrity_check().is_ok());
}

#[test]
fn foreign_keys_are_enabled_on_opened_connection() {
    let database = ProjectDatabase::from_connection(Connection::open_in_memory().unwrap()).unwrap();
    let enabled: i64 = database.connection().query_row("PRAGMA foreign_keys", [], |row| row.get(0)).unwrap();
    assert_eq!(enabled, 1);
}
