// Hustler Desktop Shell — K-006 + K-010
//
// K-006: Python sidecar başlatma
//   - port=0 trick ile dinamik port
//   - token/port env ile verilir, hazır olma /health ile yoklanır
//   - Windows Job Object ile yetim süreç önlenir
//
// K-010: IPC Köprüsü
//   - Frontend hiçbir zaman doğrudan HTTP çağrısı yapmaz
//   - Rust, Bearer token'ı ekleyerek 127.0.0.1'e proxy eder
//   - İzin listesi dışı rotalar reddedilir

use std::{
    io::{Read, Write},
    net::{TcpListener, TcpStream},
    process::{Child, Command, Stdio},
    time::Duration,
};

use anyhow::Context;
use serde::{Deserialize, Serialize};
use tauri::{Emitter, Manager, State};

// ---------------------------------------------------------------------------
// Sidecar durumu — Tauri State'e eklenir, frontend'e asla açılmaz
// ---------------------------------------------------------------------------
pub struct SidecarState {
    pub port: u16,
    pub token: String,
    pub client: reqwest::Client,
}

// ---------------------------------------------------------------------------
// İzin listesi — K-010 ve K-702 Akış Rotaları
// ---------------------------------------------------------------------------
fn is_route_allowed(route: &str) -> bool {
    let trimmed = route.trim();
    if trimmed.is_empty()
        || !trimmed.starts_with('/')
        || trimmed.contains("..")
        || trimmed.contains("//")
    {
        return false;
    }

    let clean = trimmed.split('?').next().unwrap_or("");
    if clean.is_empty() || !clean.starts_with('/') {
        return false;
    }

    let exact_matches = [
        "/health",
        "/events",
        "/api/v1/system/shutdown",
    ];
    if exact_matches.contains(&clean) {
        return true;
    }

    let allowed_prefixes = [
        "/api/v1/discovery",
        "/api/v1/script",
        "/api/v1/audio",
        "/api/v1/render",
        "/api/v1/pipeline",
        "/api/v1/assistant",
        "/api/v1/jobs",
        "/api/v1/channels",
        "/api/v1/diagnostics",
        "/api/v1/session",
    ];

    for prefix in allowed_prefixes {
        if clean == prefix || clean.starts_with(&format!("{prefix}/")) {
            return true;
        }
    }

    false
}

fn resolve_route_timeout_secs(route: &str) -> u64 {
    let clean = route.trim().split('?').next().unwrap_or("");
    if clean.ends_with("/templates/from-url")
        || clean.ends_with("/tts")
        || clean.ends_with("/render")
        || clean.ends_with("/render-job")
        || clean == "/api/v1/pipeline/audio"
        || clean == "/api/v1/audio"
        || clean == "/api/v1/pipeline/preview"
        || clean == "/api/v1/diagnostics/export"
    {
        return 180;
    }
    30
}

// ---------------------------------------------------------------------------
// IPC proxy komutu (K-010 ve K-702)
// ---------------------------------------------------------------------------
#[derive(Debug, Serialize, Deserialize)]
pub struct ProxyRequest {
    pub method: String,
    pub route: String,
    pub body: Option<serde_json::Value>,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct ProxyResponse {
    pub status: u16,
    pub body: serde_json::Value,
}

pub mod ipc {
    use super::*;

    pub async fn execute_sidecar_call(
        state: &SidecarState,
        method: &str,
        route: &str,
        body: Option<serde_json::Value>,
    ) -> Result<ProxyResponse, String> {
        if !is_route_allowed(route) {
            return Err(format!("Route '{}' is not in the allowlist", route));
        }

        let url = format!("http://127.0.0.1:{}{}", state.port, route);

        let mut builder = match method.to_uppercase().as_str() {
            "GET" => state.client.get(&url),
            "POST" => state.client.post(&url),
            "PATCH" => state.client.patch(&url),
            "DELETE" => state.client.delete(&url),
            m => return Err(format!("Unsupported method: {m}")),
        }
        .header("Authorization", format!("Bearer {}", state.token))
        .timeout(Duration::from_secs(resolve_route_timeout_secs(route)));

        if let Some(ref b) = body {
            builder = builder.json(b);
        }

        let resp = builder
            .send()
            .await
            .map_err(|e| format!("Request failed: {e}"))?;

        let status = resp.status().as_u16();
        let resp_body: serde_json::Value = resp
            .json()
            .await
            .unwrap_or(serde_json::json!({"raw": "non-json response"}));

        Ok(ProxyResponse {
            status,
            body: resp_body,
        })
    }

    #[tauri::command]
    pub async fn proxy_request(
        req: ProxyRequest,
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        execute_sidecar_call(&state, &req.method, &req.route, req.body).await
    }

    #[tauri::command]
    pub async fn flow_discovery_run(
        topic: String,
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        let payload = serde_json::json!({
            "topic": topic,
            "max_results": 20,
            "score_threshold": 30.0
        });
        execute_sidecar_call(&state, "POST", "/api/v1/discovery/run", Some(payload)).await
    }

    #[tauri::command]
    pub async fn flow_generate_script(
        idea_id: String,
        topic: String,
        title: String,
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        let payload = serde_json::json!({
            "idea_id": idea_id,
            "topic": topic,
            "title": title
        });
        execute_sidecar_call(&state, "POST", "/api/v1/pipeline/script", Some(payload)).await
    }

    #[tauri::command]
    pub async fn flow_save_script(
        script_id: String,
        title: String,
        full_text: String,
        scenes: Vec<serde_json::Value>,
        claims: Vec<serde_json::Value>,
        is_approved: bool,
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        let payload = serde_json::json!({
            "script_id": script_id,
            "title": title,
            "full_text": full_text,
            "scenes": scenes,
            "claims": claims,
            "is_approved": is_approved
        });
        execute_sidecar_call(&state, "POST", "/api/v1/pipeline/script/save", Some(payload)).await
    }

    #[tauri::command]
    pub async fn flow_generate_audio(
        script_id: String,
        voice_id: String,
        text: String,
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        let payload = serde_json::json!({
            "script_id": script_id,
            "voice_id": voice_id,
            "text": text
        });
        execute_sidecar_call(&state, "POST", "/api/v1/pipeline/audio", Some(payload)).await
    }

    #[tauri::command]
    pub async fn flow_prepare_assets(
        script_id: String,
        slots: Vec<serde_json::Value>,
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        let payload = serde_json::json!({
            "script_id": script_id,
            "slots": slots
        });
        execute_sidecar_call(&state, "POST", "/api/v1/pipeline/assets", Some(payload)).await
    }

    #[tauri::command]
    pub async fn flow_generate_preview(
        script_id: String,
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        let payload = serde_json::json!({
            "script_id": script_id
        });
        execute_sidecar_call(&state, "POST", "/api/v1/pipeline/preview", Some(payload)).await
    }

    #[tauri::command]
    pub async fn flow_trigger_render(
        profile: String,
        script_id: String,
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        let payload = serde_json::json!({
            "profile": profile,
            "script_id": script_id
        });
        execute_sidecar_call(&state, "POST", "/api/v1/pipeline/render", Some(payload)).await
    }

    #[tauri::command]
    pub async fn flow_get_job_status(
        job_id: String,
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        let route = format!("/api/v1/jobs/{}", job_id);
        execute_sidecar_call(&state, "GET", &route, None).await
    }

    #[tauri::command]
    pub async fn flow_cancel_job(
        job_id: String,
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        let route = format!("/api/v1/jobs/{}/cancel", job_id);
        execute_sidecar_call(&state, "POST", &route, None).await
    }

    #[tauri::command]
    pub async fn flow_get_active_session(
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        execute_sidecar_call(&state, "GET", "/api/v1/pipeline/session/active", None).await
    }

    #[tauri::command]
    pub async fn flow_save_active_session(
        payload: serde_json::Value,
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        execute_sidecar_call(&state, "POST", "/api/v1/pipeline/session/save", Some(payload)).await
    }

    #[tauri::command]
    pub async fn diagnostics_export_bundle(
        format: Option<String>,
        state: State<'_, SidecarState>,
    ) -> Result<ProxyResponse, String> {
        let fmt = format.unwrap_or_else(|| "json".to_string());
        let route = format!("/api/v1/diagnostics/export?format={}", fmt);
        execute_sidecar_call(&state, "POST", &route, None).await
    }

    #[tauri::command]
    pub async fn pick_media_file(extensions: Vec<String>) -> Result<Option<String>, String> {
        tokio::task::spawn_blocking(move || win_pick_file(&extensions))
            .await
            .map_err(|e| format!("Dosya seçici görevi başarısız: {e}"))?
    }

    #[tauri::command]
    pub async fn save_output_file(
        source_path: String,
        suggested_name: String,
        app: tauri::AppHandle,
    ) -> Result<Option<String>, String> {
        let base_dir = resolve_runtime_data_dir(&app).ok();
        let src = resolve_existing_source(&source_path, base_dir.as_deref())?;
        let name = if suggested_name.trim().is_empty() {
            src.file_name()
                .and_then(|n| n.to_str())
                .unwrap_or("shorts.mp4")
                .to_string()
        } else {
            suggested_name
        };
        let picked = tokio::task::spawn_blocking(move || win_save_file(&name))
            .await
            .map_err(|e| format!("Kayıt penceresi görevi başarısız: {e}"))??;
        match picked {
            Some(dest) => Ok(Some(copy_file_to_destination(&src, std::path::Path::new(&dest))?)),
            None => Ok(None),
        }
    }

    #[tauri::command]
    pub async fn copy_text_native(text: String) -> Result<(), String> {
        win_copy_text(&text)
    }

    #[tauri::command]
    pub async fn open_external_url(url: String) -> Result<(), String> {
        let clean = validate_external_url(&url)?;
        win_open_url(&clean)
    }
}

const ALLOWED_EXTERNAL_YOUTUBE_HOSTS: &[&str] = &[
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "music.youtube.com",
    "studio.youtube.com",
];

fn validate_external_url(raw: &str) -> Result<String, String> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Err("Harici URL boş olamaz".into());
    }
    if !trimmed.starts_with("https://") {
        return Err("Yalnızca https:// şemalı bağlantılara izin verilir".into());
    }
    if trimmed.chars().any(|c| c.is_control() || c.is_whitespace()) {
        return Err("URL geçersiz boşluk veya kontrol karakteri içeriyor".into());
    }
    let after_scheme = &trimmed["https://".len()..];
    let authority = after_scheme.split(['/', '?', '#']).next().unwrap_or("");
    if authority.is_empty() || authority.contains('@') {
        return Err("Geçersiz URL alan adı".into());
    }
    let host = authority.to_ascii_lowercase();
    if !ALLOWED_EXTERNAL_YOUTUBE_HOSTS.contains(&host.as_str()) {
        return Err(format!("İzin verilmeyen harici alan adı: {host}"));
    }
    Ok(trimmed.to_string())
}

fn normalize_extensions(extensions: &[String]) -> Vec<String> {
    let cleaned: Vec<String> = extensions
        .iter()
        .map(|s| s.trim().trim_start_matches('.').to_ascii_lowercase())
        .filter(|s| !s.is_empty() && s.bytes().all(|b| b.is_ascii_alphanumeric()))
        .collect();
    if cleaned.is_empty() {
        vec!["mp4", "mov", "webm", "png", "jpg"]
            .into_iter()
            .map(str::to_string)
            .collect()
    } else {
        cleaned
    }
}

fn build_filter_spec_pattern(extensions: &[String]) -> String {
    normalize_extensions(extensions)
        .into_iter()
        .map(|ext| format!("*.{ext}"))
        .collect::<Vec<_>>()
        .join(";")
}

fn resolve_existing_source(
    source_path: &str,
    base_dir: Option<&std::path::Path>,
) -> Result<std::path::PathBuf, String> {
    let trimmed = source_path.trim();
    if trimmed.is_empty() {
        return Err("Kaynak dosya yolu boş olamaz".into());
    }
    let rel = std::path::Path::new(trimmed);
    if rel
        .components()
        .any(|c| matches!(c, std::path::Component::ParentDir))
    {
        return Err("Geçersiz kaynak dosya yolu".into());
    }
    if rel.is_file() {
        return Ok(rel.to_path_buf());
    }
    if !rel.is_absolute() {
        if let Some(base) = base_dir {
            let candidate = base.join(rel);
            if candidate.is_file() {
                return Ok(candidate);
            }
        }
    }
    Err(format!("Kaynak dosya bulunamadı: {trimmed}"))
}

fn copy_file_to_destination(
    src: &std::path::Path,
    dest: &std::path::Path,
) -> Result<String, String> {
    if let Some(parent) = dest.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("Hedef klasör oluşturulamadı: {e}"))?;
    }
    if src != dest {
        std::fs::copy(src, dest).map_err(|e| format!("Dosya kopyalanamadı: {e}"))?;
    }
    Ok(dest.to_string_lossy().to_string())
}

#[cfg(windows)]
mod win_native {
    use windows::{
        core::{HSTRING, PCWSTR},
        Win32::{
            Foundation::{ERROR_CANCELLED, GlobalFree, HANDLE, RPC_E_CHANGED_MODE},
            System::{
                Com::{
                    CoCreateInstance, CoInitializeEx, CoTaskMemFree, CoUninitialize,
                    CLSCTX_INPROC_SERVER, COINIT_APARTMENTTHREADED,
                },
                DataExchange::{CloseClipboard, EmptyClipboard, OpenClipboard, SetClipboardData},
                Memory::{GlobalAlloc, GlobalLock, GlobalUnlock, GMEM_MOVEABLE},
            },
            UI::Shell::{
                Common::COMDLG_FILTERSPEC, FileOpenDialog, FileSaveDialog, IFileOpenDialog,
                IFileSaveDialog, ShellExecuteW, FOS_FILEMUSTEXIST, FOS_NOCHANGEDIR,
                FOS_OVERWRITEPROMPT, FOS_PATHMUSTEXIST, SIGDN_FILESYSPATH,
            },
            UI::WindowsAndMessaging::SW_SHOWNORMAL,
        },
    };

    struct ComScope(bool);

    impl ComScope {
        fn enter() -> Result<Self, String> {
            let hr = unsafe { CoInitializeEx(None, COINIT_APARTMENTTHREADED) };
            if hr.is_ok() {
                Ok(Self(true))
            } else if hr == RPC_E_CHANGED_MODE {
                Ok(Self(false))
            } else {
                Err(format!("COM başlatılamadı: {hr:?}"))
            }
        }
    }

    impl Drop for ComScope {
        fn drop(&mut self) {
            if self.0 {
                unsafe { CoUninitialize() };
            }
        }
    }

    struct ClipboardGuard;

    impl ClipboardGuard {
        fn open() -> Result<Self, String> {
            unsafe { OpenClipboard(None) }.map_err(|e| format!("Pano açılamadı: {e}"))?;
            Ok(Self)
        }
    }

    impl Drop for ClipboardGuard {
        fn drop(&mut self) {
            let _ = unsafe { CloseClipboard() };
        }
    }

    fn is_cancelled(err: &windows::core::Error) -> bool {
        err.code() == ERROR_CANCELLED.to_hresult()
    }

    pub fn pick_file(pattern: &str) -> Result<Option<String>, String> {
        let _com = ComScope::enter()?;
        unsafe {
            let dialog: IFileOpenDialog = CoCreateInstance(&FileOpenDialog, None, CLSCTX_INPROC_SERVER)
                .map_err(|e| format!("Dosya açma penceresi oluşturulamadı: {e}"))?;
            let opts = dialog.GetOptions().map_err(|e| format!("Seçenek alınamadı: {e}"))?;
            dialog
                .SetOptions(opts | FOS_FILEMUSTEXIST | FOS_PATHMUSTEXIST | FOS_NOCHANGEDIR)
                .map_err(|e| format!("Seçenek ayarlanamadı: {e}"))?;

            let label_w = HSTRING::from("Medya Dosyaları");
            let pattern_w = HSTRING::from(pattern);
            let spec = [COMDLG_FILTERSPEC {
                pszName: PCWSTR(label_w.as_ptr()),
                pszSpec: PCWSTR(pattern_w.as_ptr()),
            }];
            dialog
                .SetFileTypes(&spec)
                .map_err(|e| format!("Filtre ayarlanamadı: {e}"))?;

            match dialog.Show(None) {
                Ok(()) => {}
                Err(e) if is_cancelled(&e) => return Ok(None),
                Err(e) => return Err(format!("Dosya seçici hatası: {e}")),
            }

            let item = dialog
                .GetResult()
                .map_err(|e| format!("Seçilen dosya alınamadı: {e}"))?;
            let pwstr = item
                .GetDisplayName(SIGDN_FILESYSPATH)
                .map_err(|e| format!("Dosya yolu okunamadı: {e}"))?;
            let path = pwstr.to_string().map_err(|e| format!("UTF-16 dönüşüm hatası: {e}"));
            CoTaskMemFree(Some(pwstr.0 as *const _));
            path.map(Some)
        }
    }

    pub fn save_file(suggested_name: &str) -> Result<Option<String>, String> {
        let _com = ComScope::enter()?;
        unsafe {
            let dialog: IFileSaveDialog = CoCreateInstance(&FileSaveDialog, None, CLSCTX_INPROC_SERVER)
                .map_err(|e| format!("Kayıt penceresi oluşturulamadı: {e}"))?;
            let opts = dialog.GetOptions().map_err(|e| format!("Seçenek alınamadı: {e}"))?;
            dialog
                .SetOptions(opts | FOS_OVERWRITEPROMPT | FOS_PATHMUSTEXIST | FOS_NOCHANGEDIR)
                .map_err(|e| format!("Seçenek ayarlanamadı: {e}"))?;

            let name_w = HSTRING::from(suggested_name);
            dialog
                .SetFileName(&name_w)
                .map_err(|e| format!("Varsayılan ad ayarlanamadı: {e}"))?;
            if let Some(ext) = std::path::Path::new(suggested_name)
                .extension()
                .and_then(|e| e.to_str())
            {
                let ext_w = HSTRING::from(ext);
                let _ = dialog.SetDefaultExtension(&ext_w);
            }

            match dialog.Show(None) {
                Ok(()) => {}
                Err(e) if is_cancelled(&e) => return Ok(None),
                Err(e) => return Err(format!("Kayıt penceresi hatası: {e}")),
            }

            let item = dialog
                .GetResult()
                .map_err(|e| format!("Hedef dosya alınamadı: {e}"))?;
            let pwstr = item
                .GetDisplayName(SIGDN_FILESYSPATH)
                .map_err(|e| format!("Hedef yol okunamadı: {e}"))?;
            let path = pwstr.to_string().map_err(|e| format!("UTF-16 dönüşüm hatası: {e}"));
            CoTaskMemFree(Some(pwstr.0 as *const _));
            path.map(Some)
        }
    }

    pub fn copy_text(text: &str) -> Result<(), String> {
        const CF_UNICODETEXT: u32 = 13;
        let wide: Vec<u16> = text.encode_utf16().chain(std::iter::once(0)).collect();
        let byte_len = wide.len() * std::mem::size_of::<u16>();

        unsafe {
            let hmem = GlobalAlloc(GMEM_MOVEABLE, byte_len)
                .map_err(|e| format!("Pano belleği ayrılamadı: {e}"))?;
            let ptr = GlobalLock(hmem) as *mut u16;
            if ptr.is_null() {
                let _ = GlobalFree(Some(hmem));
                return Err("Pano belleği kilitlenemedi".into());
            }
            std::ptr::copy_nonoverlapping(wide.as_ptr(), ptr, wide.len());
            let _ = GlobalUnlock(hmem);

            let _clip = match ClipboardGuard::open() {
                Ok(g) => g,
                Err(err) => {
                    let _ = GlobalFree(Some(hmem));
                    return Err(err);
                }
            };
            if let Err(e) = EmptyClipboard() {
                let _ = GlobalFree(Some(hmem));
                return Err(format!("Pano temizlenemedi: {e}"));
            }
            if let Err(e) = SetClipboardData(CF_UNICODETEXT, Some(HANDLE(hmem.0))) {
                let _ = GlobalFree(Some(hmem));
                return Err(format!("Panoya yazılamadı: {e}"));
            }
        }
        Ok(())
    }

    pub fn open_url(url: &str) -> Result<(), String> {
        let op = HSTRING::from("open");
        let target = HSTRING::from(url);
        let hinst = unsafe {
            ShellExecuteW(
                None,
                PCWSTR(op.as_ptr()),
                PCWSTR(target.as_ptr()),
                PCWSTR::null(),
                PCWSTR::null(),
                SW_SHOWNORMAL,
            )
        };
        if (hinst.0 as isize) <= 32 {
            return Err(format!("Tarayıcı açılamadı (ShellExecuteW kodu: {})", hinst.0 as isize));
        }
        Ok(())
    }
}

fn win_pick_file(extensions: &[String]) -> Result<Option<String>, String> {
    #[cfg(windows)]
    {
        let pattern = build_filter_spec_pattern(extensions);
        win_native::pick_file(&pattern)
    }
    #[cfg(not(windows))]
    {
        let _ = extensions;
        Err("Yerel dosya seçici yalnızca Windows üzerinde desteklenir.".into())
    }
}

fn win_save_file(suggested_name: &str) -> Result<Option<String>, String> {
    #[cfg(windows)]
    {
        win_native::save_file(suggested_name)
    }
    #[cfg(not(windows))]
    {
        let _ = suggested_name;
        Err("Yerel kaydetme penceresi yalnızca Windows üzerinde desteklenir.".into())
    }
}

fn win_copy_text(text: &str) -> Result<(), String> {
    #[cfg(windows)]
    {
        win_native::copy_text(text)
    }
    #[cfg(not(windows))]
    {
        let _ = text;
        Err("Yerel pano yalnızca Windows üzerinde desteklenir.".into())
    }
}

fn win_open_url(url: &str) -> Result<(), String> {
    #[cfg(windows)]
    {
        win_native::open_url(url)
    }
    #[cfg(not(windows))]
    {
        let _ = url;
        Err("Harici tarayıcı açma yalnızca Windows üzerinde desteklenir.".into())
    }
}

// ---------------------------------------------------------------------------
// Windows Job Object — parent ölünce child da ölür (K-006)
// ---------------------------------------------------------------------------
#[cfg(windows)]
fn attach_job_object(pid: u32) -> anyhow::Result<()> {
    use windows::{
        Win32::System::{
            JobObjects::{
                AssignProcessToJobObject, CreateJobObjectW,
                JOBOBJECT_EXTENDED_LIMIT_INFORMATION, JobObjectExtendedLimitInformation,
                JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
            },
            Threading::{OpenProcess, PROCESS_SET_QUOTA, PROCESS_TERMINATE},
        },
    };

    unsafe {
        let job = CreateJobObjectW(None, None).context("Job Object oluşturulamadı")?;

        let mut info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION::default();
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;

        windows::Win32::System::JobObjects::SetInformationJobObject(
            job,
            JobObjectExtendedLimitInformation,
            &raw const info as *const _,
            std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
        )
        .context("Job bilgisi ayarlanamadı")?;

        let proc_handle =
            OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, false, pid).context("Süreç handle alınamadı")?;

        AssignProcessToJobObject(job, proc_handle).context("Job Object ataması başarısız")?;
    }

    Ok(())
}

// ---------------------------------------------------------------------------
// Sidecar başlatma (K-006)
//   - Token Rust'ta üretilir, ortam değişkeniyle iletilir (argv süreç listesinde
//     görünür, stdout loglara/pipe'lara sızar). Python okuyunca env'den siler.
//   - Port Rust'ta ayrılır (HUSTLER_PORT); hazır olma /health yoklamasıyla anlaşılır.
//   - stdout/stderr null: kimsenin okumadığı pipe dolunca sidecar bloklanır/kırılır.
// ---------------------------------------------------------------------------
const TOKEN_ENV_VAR: &str = "HUSTLER_SESSION_TOKEN";
const PORT_ENV_VAR: &str = "HUSTLER_PORT";
const DATA_DIR_ENV_VAR: &str = "HUSTLER_DATA_DIR";
const DB_PATH_ENV_VAR: &str = "HUSTLER_DB_PATH";
const STARTUP_TIMEOUT: Duration = Duration::from_secs(20);

fn generate_token() -> anyhow::Result<String> {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes).map_err(|e| anyhow::anyhow!("CSPRNG hatası: {e}"))?;
    Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
}

fn reserve_free_port() -> anyhow::Result<u16> {
    let listener = TcpListener::bind(("127.0.0.1", 0)).context("Boş port bulunamadı")?;
    Ok(listener.local_addr()?.port())
}

fn health_ok(port: u16) -> bool {
    let addr = std::net::SocketAddr::from(([127, 0, 0, 1], port));
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(300)) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(500)));
    if stream
        .write_all(b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        .is_err()
    {
        return false;
    }
    let mut buf = [0u8; 32];
    matches!(stream.read(&mut buf), Ok(n) if n > 0 && buf[..n].starts_with(b"HTTP/1.1 200"))
}

static SHUTDOWN_TRIGGERED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

pub fn send_graceful_shutdown(port: u16, token: &str) {
    if SHUTDOWN_TRIGGERED.swap(true, std::sync::atomic::Ordering::SeqCst) {
        return;
    }
    let addr = std::net::SocketAddr::from(([127, 0, 0, 1], port));
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(500)) else {
        log::warn!("[Shutdown] Sidecar TCP soketine bağlanılamadı (port: {port})");
        return;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(1500)));
    let _ = stream.set_write_timeout(Some(Duration::from_millis(1000)));

    let request = format!(
        "POST /api/v1/system/shutdown HTTP/1.1\r\n\
         Host: 127.0.0.1\r\n\
         Authorization: Bearer {token}\r\n\
         Content-Length: 0\r\n\
         Connection: close\r\n\r\n"
    );

    if let Err(e) = stream.write_all(request.as_bytes()) {
        log::warn!("[Shutdown] Sidecar kapanış komutu gönderilemedi: {e}");
        return;
    }

    let mut buf = [0u8; 128];
    let _ = stream.read(&mut buf);
    log::info!("[Shutdown] Sidecar zarifçe kapatıldı (/api/v1/system/shutdown tetiklendi).");

    // HTTP yanıtı sonrası sürecin ve TCP dinleyicisinin kapanmasını bekle (maksimum 2 saniye)
    let wait_start = std::time::Instant::now();
    let max_wait = Duration::from_secs(2);
    while wait_start.elapsed() < max_wait {
        std::thread::sleep(Duration::from_millis(50));
        if TcpStream::connect_timeout(&addr, Duration::from_millis(50)).is_err() {
            log::info!(
                "[Shutdown] Sidecar soketi kapandı ({:?} içinde temiz kapanış doğrulandı).",
                wait_start.elapsed()
            );
            break;
        }
    }
}

fn resolve_sidecar_binary() -> Option<std::path::PathBuf> {
    if cfg!(debug_assertions) && std::env::var("HUSTLER_FORCE_BUNDLED_SIDECAR").is_err() {
        return None;
    }

    // 1. Üretim paketi: Mevcut uygulamanın yanında veya binaries klasöründe
    if let Ok(current_exe) = std::env::current_exe() {
        if let Some(parent) = current_exe.parent() {
            let candidates = [
                parent.join("hustler-sidecar.exe"),
                parent.join("hustler-sidecar-x86_64-pc-windows-msvc.exe"),
                parent.join("binaries").join("hustler-sidecar-x86_64-pc-windows-msvc.exe"),
                parent.join("binaries").join("hustler-sidecar.exe"),
            ];
            for candidate in candidates {
                if candidate.exists() {
                    return Some(candidate);
                }
            }
        }
    }

    // 2. Geliştirme modu yedek: src-tauri/binaries dizini
    let manifest_dir = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let dev_candidates = [
        manifest_dir.join("binaries").join("hustler-sidecar-x86_64-pc-windows-msvc.exe"),
        manifest_dir.join("binaries").join("hustler-sidecar.exe"),
    ];
    dev_candidates
        .into_iter()
        .find(|candidate| candidate.exists())
}

fn resolve_runtime_data_dir(app: &tauri::AppHandle) -> anyhow::Result<std::path::PathBuf> {
    if resolve_sidecar_binary().is_some() {
        let dir = app
            .path()
            .app_local_data_dir()
            .context("Yerel uygulama veri dizini alınamadı")?;
        std::fs::create_dir_all(&dir).context("Uygulama veri dizini oluşturulamadı")?;
        Ok(dir)
    } else {
        let mut repo_root = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        repo_root.pop(); // src-tauri -> desktop
        repo_root.pop(); // desktop -> apps
        repo_root.pop(); // apps -> Hustler
        Ok(repo_root)
    }
}

fn spawn_sidecar(data_dir: &std::path::Path) -> anyhow::Result<(Child, u16, String)> {
    let port = reserve_free_port()?;
    let token = generate_token()?;

    let mut child = if let Some(binary_path) = resolve_sidecar_binary() {
        log::info!("Sidecar yürütülebilir dosyadan başlatılıyor: {:?}", binary_path);
        let mut cmd = Command::new(binary_path);
        cmd.current_dir(data_dir)
            .env(DATA_DIR_ENV_VAR, data_dir.as_os_str())
            .env(DB_PATH_ENV_VAR, data_dir.join("hustler_core.db").as_os_str())
            .env(TOKEN_ENV_VAR, &token)
            .env(PORT_ENV_VAR, port.to_string())
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());

        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW
        }

        cmd.spawn().context("Derlenmiş Python sidecar binary'si başlatılamadı")?
    } else {
        log::info!("Sidecar geliştirme modunda 'uv' üzerinden başlatılıyor");
        let mut cmd = Command::new("uv");
        cmd.args(["run", "python", "-m", "services.core.hustler.main"])
            .current_dir(data_dir)
            .env(DATA_DIR_ENV_VAR, data_dir.as_os_str())
            .env(DB_PATH_ENV_VAR, data_dir.join("hustler_core.db").as_os_str())
            .env(TOKEN_ENV_VAR, &token)
            .env(PORT_ENV_VAR, port.to_string())
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());

        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW
        }

        cmd.spawn().context("Python sidecar başlatılamadı")?
    };

    // Windows Job Object — yetim süreç koruması
    #[cfg(windows)]
    {
        let pid = child.id();
        if let Err(e) = attach_job_object(pid) {
            let _ = child.kill();
            return Err(e.context("Job Object ataması başarısız"));
        }
    }

    let start = std::time::Instant::now();
    loop {
        if health_ok(port) {
            return Ok((child, port, token));
        }
        if let Some(status) = child.try_wait()? {
            anyhow::bail!("Sidecar erken sonlandı: {status}");
        }
        if start.elapsed() > STARTUP_TIMEOUT {
            let _ = child.kill();
            anyhow::bail!("Sidecar {STARTUP_TIMEOUT:?} içinde /health yanıtı vermedi");
        }
        std::thread::sleep(Duration::from_millis(150));
    }
}

// ---------------------------------------------------------------------------
// K-703: SSE Olay Köprüsü (Tauri Event Bridge & Reconnect Resilience)
// ---------------------------------------------------------------------------
fn spawn_event_bridge(app_handle: tauri::AppHandle, port: u16, token: String) {
    tauri::async_runtime::spawn(async move {
        let client = reqwest::Client::builder()
            .timeout(Duration::from_secs(3600))
            .build()
            .unwrap_or_default();

        let url = format!("http://127.0.0.1:{port}/events");
        let mut attempt = 0u32;

        loop {
            attempt += 1;
            let state_str = if attempt == 1 { "connecting" } else { "reconnecting" };
            let _ = app_handle.emit("hustler:connection_state", serde_json::json!({
                "state": state_str,
                "attempt": attempt
            }));

            log::info!("[SSE Bridge] Bağlantı deneniyor (deneme {attempt}): {url}");

            let req = client
                .get(&url)
                .header("Authorization", format!("Bearer {token}"))
                .send()
                .await;

            match req {
                Ok(mut resp) if resp.status().is_success() => {
                    log::info!("[SSE Bridge] SSE Akışına bağlandı: 200 OK");
                    attempt = 0;
                    let _ = app_handle.emit("hustler:connection_state", serde_json::json!({
                        "state": "connected"
                    }));

                    let mut buffer = String::new();
                    loop {
                        match resp.chunk().await {
                            Ok(Some(chunk)) => {
                                if let Ok(text) = std::str::from_utf8(&chunk) {
                                    buffer.push_str(text);
                                    while let Some(pos) = buffer.find("\n\n") {
                                        let message = buffer[..pos].to_string();
                                        buffer = buffer[pos + 2..].to_string();

                                        for line in message.lines() {
                                            if let Some(json_str) = line.strip_prefix("data: ") {
                                                if let Ok(val) = serde_json::from_str::<serde_json::Value>(json_str) {
                                                    let _ = app_handle.emit("hustler:event", val);
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                            Ok(None) => {
                                log::warn!("[SSE Bridge] SSE akışı kapandı (EOF).");
                                break;
                            }
                            Err(e) => {
                                log::warn!("[SSE Bridge] SSE okuma hatası: {e}");
                                break;
                            }
                        }
                    }
                }
                Ok(resp) => {
                    log::warn!("[SSE Bridge] Sunucu hatası: {}", resp.status());
                }
                Err(e) => {
                    log::warn!("[SSE Bridge] Bağlantı açılamadı: {e}");
                }
            }

            let _ = app_handle.emit("hustler:connection_state", serde_json::json!({
                "state": "disconnected",
                "attempt": attempt
            }));

            let backoff_ms = std::cmp::min(200u64.saturating_mul(1u64 << std::cmp::min(attempt, 5)), 5000u64);
            tokio::time::sleep(Duration::from_millis(backoff_ms)).await;
        }
    });
}

// ---------------------------------------------------------------------------
// Tauri giriş noktası
// ---------------------------------------------------------------------------
#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .setup(|app| {
            if cfg!(debug_assertions) {
                app.handle().plugin(
                    tauri_plugin_log::Builder::default()
                        .level(log::LevelFilter::Info)
                        .build(),
                )?;
            }

            let data_dir = resolve_runtime_data_dir(app.handle()).expect("Veri dizini hazırlanamadı");
            let _ = app.asset_protocol_scope().allow_directory(&data_dir, true);
            let (_child, port, token) =
                spawn_sidecar(&data_dir).expect("Sidecar başlatılamadı");

            log::info!("Sidecar bağlandı: port={port}");

            let client = reqwest::Client::builder()
                .connect_timeout(Duration::from_secs(5))
                .build()
                .expect("HTTP client oluşturulamadı");

            let handle_clone = app.handle().clone();
            spawn_event_bridge(handle_clone, port, token.clone());

            app.manage(SidecarState { port, token, client });

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            ipc::proxy_request,
            ipc::flow_discovery_run,
            ipc::flow_generate_script,
            ipc::flow_save_script,
            ipc::flow_generate_audio,
            ipc::flow_prepare_assets,
            ipc::flow_generate_preview,
            ipc::flow_trigger_render,
            ipc::flow_get_job_status,
            ipc::flow_cancel_job,
            ipc::flow_get_active_session,
            ipc::flow_save_active_session,
            ipc::diagnostics_export_bundle,
            ipc::pick_media_file,
            ipc::save_output_file,
            ipc::copy_text_native,
            ipc::open_external_url
        ])
        .build(tauri::generate_context!())
        .expect("Tauri oluşturulamadı");

    app.run(|app_handle, event| {
        if let tauri::RunEvent::Exit = event {
            log::info!("[Tauri] RunEvent::Exit yakalandı, pencereler gizleniyor ve sidecar zarifçe kapatılıyor...");
            for window in app_handle.webview_windows().values() {
                let _ = window.hide();
            }
            if let Some(state) = app_handle.try_state::<SidecarState>() {
                send_graceful_shutdown(state.port, &state.token);
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_is_route_allowed_valid_and_query_params() {
        assert!(is_route_allowed("/api/v1/jobs?limit=20"));
        assert!(is_route_allowed("/api/v1/channels?refresh=true"));
        assert!(is_route_allowed("/api/v1/script"));
        assert!(is_route_allowed("/api/v1/session/active"));
        assert!(is_route_allowed("/health"));
        assert!(is_route_allowed("/events"));
        assert!(is_route_allowed("/api/v1/system/shutdown"));
    }

    #[test]
    fn test_is_route_allowed_traversal_and_invalid() {
        assert!(!is_route_allowed("/api/v1/channels/../admin"));
        assert!(!is_route_allowed("//evil.com"));
        assert!(!is_route_allowed("/admin"));
        assert!(!is_route_allowed(""));
        assert!(!is_route_allowed("api/v1/jobs"));
        assert!(!is_route_allowed("/api/v1/unknown"));
    }

    #[test]
    fn test_resolve_route_timeout_secs() {
        assert_eq!(resolve_route_timeout_secs("/api/v1/channels/ch1/templates/from-url"), 180);
        assert_eq!(resolve_route_timeout_secs("/api/v1/channels/ch1/templates/tpl1/tts?lang=tr"), 180);
        assert_eq!(resolve_route_timeout_secs("/api/v1/channels/ch1/templates/tpl1/render"), 180);
        assert_eq!(resolve_route_timeout_secs("/api/v1/pipeline/audio"), 180);
        assert_eq!(resolve_route_timeout_secs("/api/v1/pipeline/preview"), 180);
        assert_eq!(resolve_route_timeout_secs("/api/v1/jobs?limit=20"), 30);
        assert_eq!(resolve_route_timeout_secs("/health"), 30);
    }

    #[test]
    fn test_native_filter_spec_and_extension_sanitization() {
        let exts = vec![".mp4".into(), " MOV ".into(), "bad/ext".into(), "png".into()];
        assert_eq!(normalize_extensions(&exts), vec!["mp4", "mov", "png"]);
        assert_eq!(build_filter_spec_pattern(&exts), "*.mp4;*.mov;*.png");
        assert_eq!(build_filter_spec_pattern(&[]), "*.mp4;*.mov;*.webm;*.png;*.jpg");
    }

    #[test]
    fn test_resolve_existing_source_and_copy_to_destination() {
        let stamp = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .expect("time")
            .as_nanos();
        let dir = std::env::temp_dir().join(format!("hustler_rust_test_{stamp}"));
        std::fs::create_dir_all(dir.join("renders")).expect("mkdir");
        let src_rel = "renders/sample.mp4";
        std::fs::write(dir.join(src_rel), b"mp4-content").expect("write");

        let resolved = resolve_existing_source(src_rel, Some(&dir)).expect("resolve");
        assert_eq!(resolved, dir.join(src_rel));
        assert!(resolve_existing_source("../escape.mp4", Some(&dir)).is_err());
        assert!(resolve_existing_source("", Some(&dir)).is_err());

        let dest = dir.join("export").join("saved.mp4");
        let copied = copy_file_to_destination(&resolved, &dest).expect("copy");
        assert_eq!(copied, dest.to_string_lossy());
        assert_eq!(std::fs::read(&dest).expect("read"), b"mp4-content");

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[cfg(windows)]
    #[test]
    fn test_copy_text_native_writes_unicode_to_clipboard() {
        if let Err(err) = win_copy_text("Hustler Çeşitli Pano Testi 9:16") {
            assert!(
                err.contains("0x80070005") || err.contains("E_ACCESSDENIED"),
                "unexpected clipboard error: {err}"
            );
        }
    }

    #[test]
    fn test_validate_external_url_allows_only_safe_youtube_https() {
        assert_eq!(
            validate_external_url(" https://www.youtube.com/shorts/abc123 ").expect("valid"),
            "https://www.youtube.com/shorts/abc123"
        );
        assert!(validate_external_url("https://youtu.be/xyz987").is_ok());
        assert!(validate_external_url("https://m.youtube.com/watch?v=1").is_ok());
        assert!(validate_external_url("https://studio.youtube.com/channel/UC1").is_ok());
        assert!(validate_external_url("https://music.youtube.com/watch?v=1").is_ok());
        assert!(validate_external_url("http://www.youtube.com/watch?v=1").is_err());
        assert!(validate_external_url("javascript:alert(1)").is_err());
        assert!(validate_external_url("https://evil.com/watch?v=1").is_err());
        assert!(validate_external_url("https://youtube.com.evil.com/watch").is_err());
        assert!(validate_external_url("https://youtube.com@evil.com/watch").is_err());
        assert!(validate_external_url("https://www.youtube.com/watch?v=1 & calc").is_err());
        assert!(validate_external_url("https://www.youtube.com/watch\ncalc").is_err());
        assert!(validate_external_url("").is_err());
    }
}
