//! Convertisseur Markdown — partie Rust.
//!
//! La fenêtre (dossier dist/) appelle les commandes déclarées ici. Les documents ne sont jamais
//! lus par la fenêtre : la liste, la conversion, le diagnostic et l'aperçu passent par ces commandes,
//! qui valident chaque chemin et ne lancent que le Python intégré ou Claude Code (aucun shell).

mod chemins;
mod claude;
mod moteur;
mod reglages;

use std::collections::HashSet;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Child, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use tauri::path::BaseDirectory;
use tauri::{AppHandle, Emitter, Manager, State};

use chemins::Entree;
use moteur::Moteur;

const LIGNES_APERCU: usize = 200;
const OCTETS_APERCU: usize = 256 * 1024;
/// Pages relues par lancement de Claude Code : au-delà, le risque d'oubli augmente.
const PAGES_PAR_PARTIE: usize = 10;

/// État partagé : une seule opération à la fois, le programme en cours, la liste des .md autorisés.
#[derive(Default)]
struct Etat {
    occupe: AtomicBool,
    processus: Mutex<Option<Child>>,
    annule: AtomicBool,
    mds_autorises: Mutex<HashSet<String>>,
}

fn cle(p: &Path) -> String {
    p.to_string_lossy().to_lowercase()
}

/// Réserve l'état « occupé » de façon atomique ; refuse si une opération est déjà en cours.
fn reserver(etat: &Etat) -> Result<(), String> {
    etat.occupe
        .compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst)
        .map(|_| ())
        .map_err(|_| "Une opération est déjà en cours.".to_string())
}

fn moteur_integre(app: &AppHandle) -> Result<Moteur, String> {
    let racine = app
        .path()
        .resolve("moteur", BaseDirectory::Resource)
        .map_err(|e| format!("Dossier du moteur introuvable : {e}"))?;
    let m = Moteur::depuis_ressources(racine);
    if !m.python().is_file() {
        return Err("Le moteur de conversion est absent de l'installation : réinstallez le logiciel.".into());
    }
    Ok(m)
}

/// Liste les documents hors du fil principal (un grand dossier ne fige pas la fenêtre).
#[tauri::command]
async fn lister_entrees(app: AppHandle, chemins: Vec<String>, recursif: bool) -> Result<Vec<Entree>, String> {
    let chemins: Vec<PathBuf> = chemins.into_iter().map(PathBuf::from).collect();
    let entrees = tauri::async_runtime::spawn_blocking(move || chemins::lister(&chemins, recursif, chemins::MAX_ENTREES))
        .await
        .map_err(|e| e.to_string())??;
    let etat = app.state::<Etat>();
    let mut autorises = etat.mds_autorises.lock().map_err(|e| e.to_string())?;
    for e in &entrees {
        autorises.insert(cle(&PathBuf::from(&e.chemin).with_extension("md")));
    }
    Ok(entrees)
}

/// Résultat d'un programme lancé : réussite, lignes JSON lues (si non émises), fin des messages d'erreur.
struct Sortie {
    succes: bool,
    lignes: Vec<String>,
    erreurs: String,
}

/// Lance une commande en gardant le processus pour pouvoir l'arrêter. Chaque ligne JSON de sa sortie est
/// gardée dans `Sortie::lignes` et, si `evenement` est donné, émise aussitôt sur cet événement.
fn executer(app: &AppHandle, etat: &Etat, mut commande: std::process::Command, evenement: Option<&str>) -> Result<Sortie, String> {
    commande.stdout(Stdio::piped()).stderr(Stdio::piped()).stdin(Stdio::null());
    let mut sortie_texte;
    let erreurs_lues;
    {
        // contrôle de l'arrêt et lancement sous le même verrou : un arrêt ne peut pas tomber entre les deux
        let mut p = etat.processus.lock().map_err(|e| e.to_string())?;
        if etat.annule.load(Ordering::SeqCst) {
            return Ok(Sortie { succes: false, lignes: vec![], erreurs: String::new() });
        }
        let mut enfant = commande.spawn().map_err(|e| format!("Lancement impossible : {e}"))?;
        moteur::rattacher_au_groupe(&enfant);
        sortie_texte = enfant.stdout.take().ok_or("Sortie indisponible")?;
        let mut flux_erreurs = enfant.stderr.take().ok_or("Sortie d'erreur indisponible")?;
        erreurs_lues = std::thread::spawn(move || {
            let mut tout = String::new();
            let _ = flux_erreurs.read_to_string(&mut tout);
            let debut = tout.char_indices().rev().nth(1999).map(|(i, _)| i).unwrap_or(0);
            tout[debut..].to_string()
        });
        *p = Some(enfant);
    }
    // chaque ligne part vers la fenêtre dès qu'elle arrive, et reste disponible pour l'appelant
    let mut gardees = Vec::new();
    moteur::lire_lignes_json(&mut sortie_texte, |ligne| {
        if let Some(ev) = evenement {
            let _ = app.emit(ev, ligne.clone());
        }
        gardees.push(ligne);
    });
    let statut = etat.processus.lock().map_err(|e| e.to_string())?.take().and_then(|mut e| e.wait().ok());
    let erreurs = erreurs_lues.join().unwrap_or_default();
    let succes = statut.is_some_and(|s| s.success()) && !etat.annule.load(Ordering::SeqCst);
    Ok(Sortie { succes, lignes: gardees, erreurs })
}

/// Lance la conversion dans un fil séparé ; chaque ligne JSON du moteur est émise sur « conversion »,
/// puis « conversion-fin » avec { annulee }. Un lot interrompu par un plantage est signalé fichier par fichier.
#[tauri::command]
fn convertir(app: AppHandle, etat: State<Etat>, chemins: Vec<String>, forcer: bool) -> Result<(), String> {
    let fichiers: Vec<PathBuf> = chemins
        .iter()
        .map(|c| chemins::valider_document(&PathBuf::from(c)))
        .collect::<Result<_, _>>()?;
    let m = moteur_integre(&app)?;
    reserver(&etat)?;
    {
        let mut autorises = etat.mds_autorises.lock().map_err(|e| e.to_string())?;
        for f in &fichiers {
            autorises.insert(cle(&f.with_extension("md")));
        }
    }
    etat.annule.store(false, Ordering::SeqCst);
    let app2 = app.clone();
    std::thread::spawn(move || {
        let etat = app2.state::<Etat>();
        for lot in moteur::lots(&fichiers, moteur::LIMITE_LIGNE_COMMANDE) {
            if etat.annule.load(Ordering::SeqCst) {
                break;
            }
            // résultats envoyés à la fenêtre document par document, pendant la conversion du lot
            match executer(&app2, &etat, m.commande_convertir(&lot, forcer), Some("conversion")) {
                Ok(sortie) => {
                    let mut recus = HashSet::new();
                    for ligne in &sortie.lignes {
                        if let Ok(v) = serde_json::from_str::<serde_json::Value>(ligne) {
                            if let Some(s) = v["source"].as_str() {
                                recus.insert(cle(Path::new(s)));
                            }
                        }
                    }
                    if etat.annule.load(Ordering::SeqCst) {
                        break;
                    }
                    // plantage du moteur : les fichiers du lot restés sans réponse sont signalés en échec
                    for f in lot.iter().filter(|f| !recus.contains(&cle(f))) {
                        let message = format!("Le moteur de conversion s'est arrêté avant ce fichier. {}", sortie.erreurs.trim());
                        let _ = app2.emit("conversion", moteur::ligne_echec(f, message.trim()));
                    }
                }
                Err(e) => {
                    let _ = app2.emit("conversion-erreur", e);
                    break;
                }
            }
        }
        let annulee = etat.annule.load(Ordering::SeqCst);
        etat.occupe.store(false, Ordering::SeqCst);
        let _ = app2.emit("conversion-fin", serde_json::json!({ "annulee": annulee }));
    });
    Ok(())
}

#[tauri::command]
async fn diagnostiquer(app: AppHandle, mds: Vec<String>) -> Result<Vec<serde_json::Value>, String> {
    let fichiers: Vec<PathBuf> = mds
        .iter()
        .map(|c| chemins::valider_md(&PathBuf::from(c)))
        .collect::<Result<_, _>>()?;
    let m = moteur_integre(&app)?;
    tauri::async_runtime::spawn_blocking(move || {
        let mut resultats = Vec::new();
        for lot in moteur::lots(&fichiers, moteur::LIMITE_LIGNE_COMMANDE) {
            let mut c = m.commande_diagnostiquer(&lot);
            c.stdin(Stdio::null()).stderr(Stdio::null()).stdout(Stdio::piped());
            // rattaché au groupe : « Arrêter » et la fermeture du logiciel arrêtent aussi le diagnostic
            let enfant = c.spawn().map_err(|e| format!("Lancement du diagnostic impossible : {e}"))?;
            moteur::rattacher_au_groupe(&enfant);
            // durée limitée : un document pathologique ne bloque pas le diagnostic indéfiniment
            let delai = moteur::delai_diagnostic(lot.len());
            let (sortie, depasse) = moteur::attendre_avec_delai(enfant, delai);
            let recus: Vec<serde_json::Value> = sortie
                .lines()
                .filter(|l| moteur::est_ligne_json(l))
                .filter_map(|l| serde_json::from_str(l).ok())
                .collect();
            let message = if depasse {
                format!("Diagnostic arrêté : plus de {} s pour ce groupe de fichiers", delai.as_secs())
            } else {
                "Le diagnostic s'est arrêté avant ce fichier".to_string()
            };
            let manquants = moteur::diagnostics_manquants(&lot, &recus, &message);
            resultats.extend(recus);
            resultats.extend(manquants);
        }
        Ok(resultats)
    })
    .await
    .map_err(|e| e.to_string())?
}

/// Arrête le programme en cours (conversion, préparation ou relecture) et les programmes qu'il a lancés.
#[tauri::command]
fn annuler(etat: State<Etat>) -> Result<(), String> {
    arreter(&etat);
    Ok(())
}

fn arreter(etat: &Etat) {
    etat.annule.store(true, Ordering::SeqCst);
    if let Ok(mut p) = etat.processus.lock() {
        if let Some(enfant) = p.as_mut() {
            let _ = enfant.kill();
        }
    }
    moteur::arreter_le_groupe();
}

/// Début d'un .md de la liste (aperçu) : 200 lignes au plus, 256 Ko au plus.
#[tauri::command]
fn lire_debut_md(etat: State<Etat>, chemin: String) -> Result<String, String> {
    let p = chemins::valider_md(&PathBuf::from(&chemin))?;
    if !etat.mds_autorises.lock().map_err(|e| e.to_string())?.contains(&cle(&p)) {
        return Err("Ce fichier ne fait pas partie de la liste.".into());
    }
    let mut octets = Vec::new();
    std::fs::File::open(&p)
        .and_then(|f| f.take(OCTETS_APERCU as u64).read_to_end(&mut octets))
        .map_err(|e| format!("Lecture impossible : {e}"))?;
    let texte = String::from_utf8_lossy(&octets);
    Ok(texte.lines().take(LIGNES_APERCU).collect::<Vec<_>>().join("\n"))
}

/// Texte de la politique de sécurité, embarqué à la compilation depuis POLITIQUE_SECURITE.md (source unique).
const POLITIQUE: &str = include_str!("../../POLITIQUE_SECURITE.md");

#[tauri::command]
fn politique() -> &'static str {
    POLITIQUE
}

#[cfg(test)]
mod tests_controle {
    #[test]
    fn ecarts_en_phrases() {
        let c = serde_json::json!({ "ecarts": [{ "page": 3, "message": "Nombres absents : 12" }, { "page": null, "message": "Images" }] });
        assert_eq!(super::phrases_ecarts(&c), vec!["Page 3 : Nombres absents : 12", "Images"]);
        assert_eq!(super::controle_impossible("x")["statut"], "a_verifier");
    }
}

#[cfg(test)]
mod tests_politique {
    #[test]
    fn politique_identique_au_fichier() {
        let fichier = std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/../POLITIQUE_SECURITE.md")).unwrap();
        assert_eq!(super::POLITIQUE, fichier);
        for interdit in ["ABSE", "Escale", "socle-abse", "Liste d'attente"] {
            assert!(!super::POLITIQUE.contains(interdit), "référence interdite : {interdit}");
        }
    }
}

#[tauri::command]
async fn claude_etat() -> claude::EtatClaude {
    tauri::async_runtime::spawn_blocking(claude::etat).await.unwrap_or(claude::EtatClaude {
        present: false,
        version: None,
        connecte: false,
        git_present: false,
    })
}

/// Ouvre la fenêtre de connexion de Claude Code, attend sa fermeture, puis renvoie le nouvel état.
#[tauri::command]
async fn reconnecter_claude() -> Result<claude::EtatClaude, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let path = std::env::var_os("PATH");
        let profil = std::env::var_os("USERPROFILE").map(PathBuf::from);
        let executable = claude::trouver_claude(path.as_deref(), profil.as_deref())
            .ok_or("Claude Code n'est pas installé sur ce poste.")?;
        claude::commande_connexion(&executable).status().map_err(|e| format!("Lancement impossible : {e}"))?;
        Ok(claude::etat())
    })
    .await
    .map_err(|e| e.to_string())?
}

/// Dossier temporaire propre à une relecture (supprimé à la fin de celle-ci).
fn dossier_temporaire() -> PathBuf {
    let nanos = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    std::env::temp_dir().join(format!("convertisseur-markdown-relecture-{}-{nanos}", std::process::id()))
}

/// Contrôle automatique d'un .md relu. Un contrôle qui n'a pas pu se faire donne toujours « à vérifier ».
fn controler(app: &AppHandle, etat: &Etat, m: &Moteur, source: &Path, md: &Path, pages: Option<(u32, u32)>)
    -> Result<serde_json::Value, String> {
    let sortie = executer(app, etat, m.commande_controler(source, md, pages), None)?;
    Ok(sortie.lignes.iter().rev()
        .filter_map(|l| serde_json::from_str::<serde_json::Value>(l).ok())
        .find(|v| v["statut"].is_string())
        .unwrap_or_else(|| controle_impossible(&format!("le contrôle s'est arrêté. {}", sortie.erreurs.trim()))))
}

fn controle_impossible(raison: &str) -> serde_json::Value {
    serde_json::json!({ "statut": "a_verifier", "ecarts": [], "erreur": raison.trim() })
}

/// Écarts d'un contrôle, en phrases pour la consigne de la seconde relecture.
fn phrases_ecarts(controle: &serde_json::Value) -> Vec<String> {
    controle["ecarts"].as_array().into_iter().flatten().filter_map(|e| {
        let message = e["message"].as_str()?;
        Some(match e["page"].as_u64() { Some(p) => format!("Page {p} : {message}"), None => message.to_string() })
    }).collect()
}

/// Relecture d'un .md : original préparé dans `temporaire`, .md découpé par groupes de pages, deux relectures
/// indépendantes de chaque partie en mode restreint, contrôle automatique de l'ensemble, puis recopie.
/// En cas d'erreur, le .md d'origine n'est pas modifié. Renvoie (modifié, résultat du contrôle).
fn relire_document(app: &AppHandle, etat: &Etat, m: &Moteur, executable: &Path, md: &Path, temporaire: &Path)
    -> Result<(bool, serde_json::Value), String> {
    let travail = temporaire.join("travail");
    std::fs::create_dir_all(&travail).map_err(|e| format!("Dossier temporaire : {e}"))?;
    let contenu = std::fs::read(md).map_err(|e| format!("Lecture de {} : {e}", md.display()))?;
    let texte = std::str::from_utf8(&contenu).map_err(|_| format!("{} n'est pas un texte UTF-8", md.display()))?;
    let arret = || if etat.annule.load(Ordering::SeqCst) { Err("Relecture arrêtée.".to_string()) } else { Ok(()) };

    // 1. original préparé : texte et images de toutes les pages
    let source = chemins::source_de(md);
    let mut info = serde_json::Value::Null;
    if let Some(s) = &source {
        let sortie = executer(app, etat, m.commande_reference(s, &temporaire.join("original")), None)?;
        arret()?;
        info = sortie.lignes.iter().rev().find_map(|l| serde_json::from_str(l).ok()).unwrap_or_default();
    }
    let pages: Vec<claude::Page> = serde_json::from_value(info["pages"].clone()).unwrap_or_default();
    let texte_entier = info["texte"].as_str().map(PathBuf::from);
    let source = source.filter(|_| texte_entier.is_some());

    // 2. deux relectures de chaque partie ; la seconde reçoit les écarts relevés après la première
    let parties = claude::decouper(texte, pages.len() as u32, PAGES_PAR_PARTIE);
    let mut relues = Vec::new();
    for (i, partie) in parties.iter().enumerate() {
        let copie = travail.join(format!("partie-{:03}.md", i + 1));
        std::fs::write(&copie, &partie.texte).map_err(|e| format!("Copie de {} : {e}", md.display()))?;
        let pages_partie: Vec<claude::Page> = pages.iter()
            .filter(|p| partie.pages.is_some_and(|(debut, fin)| (debut..=fin).contains(&p.numero))).cloned().collect();
        let original = match &texte_entier {
            _ if !pages_partie.is_empty() => claude::Original::Pages(&pages_partie),
            Some(t) => claude::Original::Texte(t),
            None => claude::Original::Absent,
        };
        for passe in 1..=2 {
            let ecarts = match &source {
                Some(s) if passe == 2 => phrases_ecarts(&controler(app, etat, m, s, &copie, partie.pages)?),
                _ => Vec::new(),
            };
            arret()?;
            let _ = app.emit("relecture-etape", serde_json::json!({
                "fichier": md, "passe": passe, "pages": partie.pages, "etape": 2 * i + passe, "total": 2 * parties.len() }));
            std::fs::write(temporaire.join("CONSIGNE.md"),
                           claude::consigne_fichier(&copie, &original, (passe == 2).then_some(ecarts.as_slice())))
                .map_err(|e| format!("Écriture de la consigne : {e}"))?;
            let sortie = executer(app, etat, claude::commande_relire(executable, temporaire), Some("relecture"))?;
            arret()?;
            if !sortie.succes {
                return Err(claude::message_echec(&sortie.lignes, &sortie.erreurs));
            }
        }
        let relue = std::fs::read_to_string(&copie).map_err(|e| format!("Lecture de la copie relue : {e}"))?;
        if relue.trim().is_empty() && !partie.texte.trim().is_empty() {
            return Err("La relecture a rendu un fichier vide : le .md n'a pas été modifié.".into());
        }
        relues.push(relue);
    }

    // 3. contrôle de l'ensemble, puis recopie ; un .md modifié entre-temps n'est jamais écrasé
    let relu = temporaire.join("relu.md");
    std::fs::write(&relu, claude::assembler(&relues)).map_err(|e| format!("Assemblage du .md relu : {e}"))?;
    let controle = match &source {
        Some(s) => controler(app, etat, m, s, &relu, None)?,
        None => controle_impossible("original introuvable ou illisible, aucune comparaison possible"),
    };
    arret()?;
    Ok((claude::recopier_si_modifie(&relu, md, &contenu)?, controle))
}

/// Relecture par Claude Code des .md cochés, un par un, dans un fil séparé.
/// Événements : « relecture-debut » { fichier }, « relecture-etape » { fichier, passe, pages, etape, total },
/// « relecture » (lignes stream-json), « relecture-document-fin » { fichier, modifie, controle },
/// « relecture-document-echec » { fichier, message }, « relecture-fin » { annulee }.
#[tauri::command]
fn relire(app: AppHandle, etat: State<Etat>, mds: Vec<String>) -> Result<(), String> {
    let fichiers: Vec<PathBuf> = mds
        .iter()
        .map(|c| chemins::valider_md(&PathBuf::from(c)))
        .collect::<Result<_, _>>()?;
    {
        let autorises = etat.mds_autorises.lock().map_err(|e| e.to_string())?;
        if fichiers.iter().any(|f| !autorises.contains(&cle(f))) {
            return Err("Un des fichiers ne fait pas partie de la liste.".into());
        }
    }
    let path = std::env::var_os("PATH");
    let profil = std::env::var_os("USERPROFILE").map(PathBuf::from);
    let executable = claude::trouver_claude(path.as_deref(), profil.as_deref())
        .ok_or("Claude Code n'est pas installé sur ce poste.")?;
    let m = moteur_integre(&app)?;
    reserver(&etat)?;
    etat.annule.store(false, Ordering::SeqCst);
    let app2 = app.clone();
    std::thread::spawn(move || {
        let etat = app2.state::<Etat>();
        for md in &fichiers {
            if etat.annule.load(Ordering::SeqCst) {
                break;
            }
            let _ = app2.emit("relecture-debut", serde_json::json!({ "fichier": md }));
            let temporaire = dossier_temporaire();
            let resultat = relire_document(&app2, &etat, &m, &executable, md, &temporaire);
            let _ = std::fs::remove_dir_all(&temporaire);
            let _ = match resultat {
                Ok((modifie, controle)) => app2.emit("relecture-document-fin",
                    serde_json::json!({ "fichier": md, "modifie": modifie, "controle": controle })),
                Err(message) => app2.emit("relecture-document-echec",
                    serde_json::json!({ "fichier": md, "message": message })),
            };
        }
        let annulee = etat.annule.load(Ordering::SeqCst);
        etat.occupe.store(false, Ordering::SeqCst);
        let _ = app2.emit("relecture-fin", serde_json::json!({ "annulee": annulee }));
    });
    Ok(())
}

fn chemin_liste(etat: &Etat, chemin: &str) -> Result<PathBuf, String> {
    let p = PathBuf::from(chemin);
    let valide = chemins::valider_md(&p).or_else(|_| chemins::valider_document(&p))?;
    let autorises = etat.mds_autorises.lock().map_err(|e| e.to_string())?;
    if !autorises.contains(&cle(&valide.with_extension("md"))) {
        return Err("Ce fichier ne fait pas partie de la liste.".into());
    }
    Ok(valide)
}

/// Ouvre un .md de la liste avec l'application par défaut du poste.
#[tauri::command]
fn ouvrir_md(app: AppHandle, etat: State<Etat>, chemin: String) -> Result<(), String> {
    use tauri_plugin_opener::OpenerExt;
    let p = chemin_liste(&etat, &chemin)?;
    chemins::valider_md(&p)?;
    app.opener().open_path(p.to_string_lossy(), None::<&str>).map_err(|e| e.to_string())
}

/// Montre un fichier de la liste (.md ou document) dans l'Explorateur.
#[tauri::command]
fn montrer_dans_dossier(app: AppHandle, etat: State<Etat>, chemin: String) -> Result<(), String> {
    use tauri_plugin_opener::OpenerExt;
    let p = chemin_liste(&etat, &chemin)?;
    app.opener().reveal_item_in_dir(p).map_err(|e| e.to_string())
}

/// Ouvre la page officielle d'installation de Claude Code (adresse fixe).
#[tauri::command]
fn ouvrir_aide_claude(app: AppHandle) -> Result<(), String> {
    use tauri_plugin_opener::OpenerExt;
    app.opener().open_url(claude::AIDE_INSTALLATION, None::<&str>).map_err(|e| e.to_string())
}

fn chemin_reglages(app: &AppHandle) -> Result<PathBuf, String> {
    Ok(app.path().app_data_dir().map_err(|e| e.to_string())?.join("reglages.json"))
}

#[tauri::command]
fn lire_reglages(app: AppHandle) -> Result<reglages::Reglages, String> {
    Ok(reglages::lire(&chemin_reglages(&app)?))
}

#[tauri::command]
fn ecrire_reglages(app: AppHandle, valeurs: reglages::Reglages) -> Result<(), String> {
    reglages::ecrire(&chemin_reglages(&app)?, &valeurs)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        // Un second lancement ramène la fenêtre existante au premier plan au lieu d'en ouvrir une autre.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(fenetre) = app.get_webview_window("main") {
                let _ = fenetre.unminimize();
                let _ = fenetre.set_focus();
            }
        }))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(Etat::default())
        .invoke_handler(tauri::generate_handler![
            lister_entrees,
            convertir,
            diagnostiquer,
            annuler,
            lire_debut_md,
            claude_etat,
            reconnecter_claude,
            relire,
            ouvrir_md,
            montrer_dans_dossier,
            ouvrir_aide_claude,
            lire_reglages,
            ecrire_reglages,
            politique
        ])
        .on_window_event(|fenetre, evenement| {
            // Fermeture pendant une opération : le programme en cours et ceux qu'il a lancés sont arrêtés
            // (aucun .md à moitié écrit grâce à l'écriture atomique du moteur).
            if let tauri::WindowEvent::CloseRequested { .. } = evenement {
                arreter(&fenetre.state::<Etat>());
            }
        })
        .run(tauri::generate_context!())
        .expect("erreur au démarrage de Convertisseur Markdown");
}
