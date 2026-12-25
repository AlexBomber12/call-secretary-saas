use anyhow::{Result, ensure};
use lettre::{
    AsyncSmtpTransport, AsyncTransport, Message, Tokio1Executor,
    transport::smtp::{
        authentication::{Credentials, Mechanism},
        client::{Tls, TlsParameters},
    },
};
use secretary::sandbox;
use std::time::Duration;

#[cfg(feature = "sandbox")]
async fn lab_tls() -> Result<TlsParameters> {
    use base64::{Engine, engine::general_purpose::STANDARD};
    use hmac::{Hmac, Mac};
    use lettre::transport::smtp::client::{Certificate, CertificateStore};
    // Disposable lab trust anchor, authenticated independently of the SMTP socket.
    let r = reqwest::Client::builder()
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .build()?
        .get("http://peer:8000/smtp-root")
        .send()
        .await?
        .error_for_status()?;
    let tag = STANDARD.decode(
        r.headers()
            .get("X-Fixture")
            .ok_or(anyhow::anyhow!("root"))?,
    )?;
    let der = r.bytes().await?;
    let mut mac =
        Hmac::<sha2::Sha256>::new_from_slice(secretary::env("MCP_FIXTURE_KEY").as_bytes())?;
    mac.update(b"smtp-root:");
    mac.update(&der);
    mac.verify_slice(&tag)?;
    Ok(TlsParameters::builder("peer".into())
        .certificate_store(CertificateStore::None)
        .add_root_certificate(Certificate::from_der(der.to_vec())?)
        .build()?)
}

pub async fn submit(
    sender: &str,
    token: &str,
    message: Option<(&str, &str, &str)>,
) -> Result<&'static str> {
    let (host, port, tls) = if sandbox() {
        #[cfg(feature = "sandbox")]
        {
            ("peer", 1587, lab_tls().await?)
        }
        #[cfg(not(feature = "sandbox"))]
        {
            anyhow::bail!("disabled")
        }
    } else {
        use secretary::runtime;
        let host = "smtp.protonmail.ch";
        (
            if runtime::site() {
                "identity-relay"
            } else {
                host
            },
            if runtime::site() { 1587 } else { 587 },
            TlsParameters::new(host.into())?,
        )
    };
    let client = AsyncSmtpTransport::<Tokio1Executor>::starttls_relay(host)?
        .port(port)
        .tls(Tls::Required(tls))
        .authentication(vec![Mechanism::Plain])
        .credentials(Credentials::new(sender.into(), token.into()))
        .timeout(Some(Duration::from_secs(4)))
        .build();
    let Some((to, subject, body)) = message else {
        ensure!(client.test_connection().await?);
        return Ok("checked");
    };
    let mail = Message::builder()
        .from(format!("Call Secretary <{sender}>").parse()?)
        .to(to.parse()?)
        .subject(subject)
        .body(body.to_owned())?;
    Ok(match client.send(mail).await {
        Ok(r) if r.is_positive() => "accepted",
        Err(e) if e.status().is_some() => "rejected",
        _ => "unknown",
    })
}
