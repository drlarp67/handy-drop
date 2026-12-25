//! Spielt Handy-Drop.ipa mit der eigenen Apple-ID aufs iPhone (gleiche Bibliothek wie iloader).
//! Spricht zeilenweise JSON ueber stdin/stdout, damit das Passwort nie in der Befehlszeile steht.
use idevice::usbmuxd::{Connection, UsbmuxdAddr, UsbmuxdConnection};
use isideload::{
    anisette::remote_v3::{ANISETTE_STATE_KEY, RemoteV3AnisetteProvider},
    auth::apple_account::{AppleAccount, TwoFactorCallbackParams, TwoFactorCallbackResponse},
    dev::{certificates::DevelopmentCertificate, developer_session::DeveloperSession},
    sideload::{SideloaderBuilder, TeamSelection, builder::MaxCertsBehavior},
    util::{
        callbacks::ExtensionsBehaviorCallbackBox, keyring_storage::KeyringStorage,
        storage::SideloadingStorage,
    },
};
use serde_json::{Value, json};
use std::{
    io::Write,
    path::PathBuf,
    sync::atomic::{AtomicU32, Ordering},
};

const SERVICE: &str = "handy-drop";
/// Apple lehnt seit Dezember 2026 viele neue Geraete-Kennungen ab (-29004), bevor das Passwort
/// ueberhaupt geprueft wird. Dann hilft nur eine frische Kennung.
const IDENTITY_TRIES: u32 = 5;
type Res<T> = Result<T, String>;

fn say(value: Value) {
    println!("{value}");
    let _ = std::io::stdout().flush();
}

fn read() -> Value {
    let mut line = String::new();
    let _ = std::io::stdin().read_line(&mut line);
    serde_json::from_str(&line).unwrap_or(Value::Null)
}

fn text(e: impl std::fmt::Display) -> String {
    e.to_string()
}

async fn run() -> Res<()> {
    let ask = read();
    let field = |name: &str| ask[name].as_str().unwrap_or_default().to_string();
    let email = field("email").trim().to_lowercase();
    if email.is_empty() {
        return Err("Apple-ID fehlt".into());
    }
    let entry = keyring::Entry::new(SERVICE, &email).map_err(text)?;
    let typed = field("password");
    let password = if typed.is_empty() {
        entry.get_password().map_err(|_| "Bitte einmal neu anmelden".to_string())?
    } else {
        typed.clone()
    };

    // Nur das genannte iPhone ansprechen, alle anderen bleiben unberuehrt
    let udid = field("udid");
    let device = UsbmuxdConnection::default()
        .await
        .map_err(text)?
        .get_devices()
        .await
        .map_err(text)?
        .into_iter()
        .find(|d| d.udid == udid && matches!(d.connection_type, Connection::Usb))
        .ok_or("Das iPhone ist nicht mehr angesteckt")?;
    let provider = device.to_provider(UsbmuxdAddr::from_env_var().map_err(text)?, SERVICE);

    say(json!({"status": "Melde mich bei Apple an"}));
    let tries = AtomicU32::new(0);
    let two_factor = |p: TwoFactorCallbackParams| {
        let round = tries.fetch_add(1, Ordering::Relaxed);
        async move {
            if round >= 5 {
                return Ok(TwoFactorCallbackResponse::Abort);
            }
            if p.unknown {
                return Ok(match p.numbers.first() {
                    Some(n) => TwoFactorCallbackResponse::SendSms(n.id),
                    None => TwoFactorCallbackResponse::SendToDevices,
                });
            }
            say(json!({"ask": "code", "sms": p.sms, "error": p.last_error}));
            Ok(match read().as_str() {
                Some(code) if !code.is_empty() => TwoFactorCallbackResponse::SubmitCode(code.into()),
                _ => TwoFactorCallbackResponse::Abort,
            })
        }
    };
    let mut identity = 1;
    let mut account = loop {
        let result = AppleAccount::builder(&email)
            .anisette_provider(
                RemoteV3AnisetteProvider::default_provider()
                    .map_err(text)?
                    .set_storage(Box::new(KeyringStorage::new(SERVICE.into()))),
            )
            .login(&password, &two_factor)
            .await;
        match result {
            Ok(account) => break account,
            Err(e) => {
                let e = e.to_string();
                if !e.contains("-29004") || identity == IDENTITY_TRIES {
                    return Err(e);
                }
                identity += 1;
                KeyringStorage::new(SERVICE.into())
                    .delete(ANISETTE_STATE_KEY)
                    .map_err(text)?;
                say(json!({"status": format!("Apple lehnt die Kennung ab, neuer Versuch {identity} von {IDENTITY_TRIES}")}));
                tokio::time::sleep(std::time::Duration::from_secs(5)).await;
            }
        }
    };
    if !typed.is_empty() {
        entry.set_password(&typed).map_err(text)?;
    }
    let session = DeveloperSession::from_account(&mut account).await.map_err(text)?;

    // Zertifikate nie ungefragt sperren: daran haengen andere selbst aufgespielte Apps
    let certs = async |list: Vec<DevelopmentCertificate>| {
        let shown: Vec<Value> = list
            .iter()
            .map(|c| json!({"name": c.name, "machine": c.machine_name, "serial": c.serial_number}))
            .collect();
        say(json!({"ask": "certs", "certs": shown}));
        Ok(read().as_str().filter(|s| !s.is_empty()).map(|s| vec![s.to_string()]))
    };
    say(json!({"status": "Spiele Handy-Drop aufs iPhone"}));
    SideloaderBuilder::<_, ExtensionsBehaviorCallbackBox>::new(session, email)
        .team_selection(TeamSelection::First)
        .max_certs_behavior(MaxCertsBehavior::Prompt(certs))
        .storage(Box::new(KeyringStorage::new(SERVICE.into())))
        .machine_name(SERVICE.into())
        .build()
        .install_app(
            &provider,
            PathBuf::from(field("ipa")),
            false,
            None::<fn(f32) -> std::future::Ready<()>>,
            None,
        )
        .await
        .map_err(text)?;
    Ok(())
}

#[tokio::main]
async fn main() {
    let _ = rustls::crypto::ring::default_provider().install_default();
    let _ = isideload::init();
    match run().await {
        Ok(()) => say(json!({"done": true})),
        Err(e) => say(json!({"error": e})),
    }
}
