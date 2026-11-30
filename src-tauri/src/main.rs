// Empêche l'ouverture d'une console supplémentaire sous Windows en version installée.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    convertisseur_markdown_lib::run()
}
