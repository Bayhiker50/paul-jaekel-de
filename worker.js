// Kontaktformular für paul-jaekel.de
// Nimmt POST /kontakt/senden entgegen und schickt die Nachricht per Cloudflare-Mail an Paul.
// Alle anderen Anfragen liefern die statischen Dateien aus.

import { EmailMessage } from "cloudflare:email";

const MAX = { name: 200, email: 200, firma: 200, anliegen: 100, nachricht: 5000 };
const ANLIEGEN = ["Erstgespräch", "Workshop", "Vortrag", "Frage zu einem Beitrag", "Sonstiges"];

function clean(v, max) {
  return String(v ?? "").replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, "").trim().slice(0, max);
}
const oneLine = (s) => s.replace(/[\r\n]+/g, " ");
const isMail = (s) => /^[^\s@<>"]+@[^\s@<>"]+\.[^\s@<>"]+$/.test(s);
const esc = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// UTF-8 → Base64 (für Betreff und Mailteile), Zeilen à 76 Zeichen
function b64(str) {
  const bytes = new TextEncoder().encode(str);
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/.{1,76}/g, "$&\r\n").trimEnd();
}
const kopf = (s) => `=?UTF-8?B?${b64(s).replace(/\r\n/g, "")}?=`;

// Baut die Mail als MIME-Text (Text- und HTML-Fassung), wie es das send_email-Binding erwartet.
function mime({ from, to, replyTo, subject, text, html }) {
  const grenze = "grenze-" + crypto.randomUUID();
  return [
    `From: "Kontaktformular paul-jaekel.de" <${from}>`,
    `To: <${to}>`,
    `Reply-To: <${replyTo}>`,
    `Subject: ${kopf(subject)}`,
    `Date: ${new Date().toUTCString()}`,
    `Message-ID: <${crypto.randomUUID()}@paul-jaekel.de>`,
    "MIME-Version: 1.0",
    `Content-Type: multipart/alternative; boundary="${grenze}"`,
    "",
    `--${grenze}`,
    "Content-Type: text/plain; charset=UTF-8",
    "Content-Transfer-Encoding: base64",
    "",
    b64(text),
    `--${grenze}`,
    "Content-Type: text/html; charset=UTF-8",
    "Content-Transfer-Encoding: base64",
    "",
    b64(html),
    `--${grenze}--`,
    "",
  ].join("\r\n");
}

const weiter = (url, ziel) => Response.redirect(new URL(ziel, url).toString(), 303);
// Fehlerseite mit kurzem Grund, damit sich Probleme ohne Dashboard erkennen lassen.
const fehler = (url, grund) => weiter(url, "/kontakt/fehler?grund=" + encodeURIComponent(String(grund).slice(0, 200)));

async function senden(request, env) {
  const url = new URL(request.url);
  let form;
  try { form = await request.formData(); } catch { return fehler(url, "formular-unlesbar"); }

  // Spam-Schutz ohne fremde Dienste: verstecktes Feld muss leer bleiben, Formular nicht schneller als 3 s ausgefüllt.
  if (clean(form.get("website"), 100)) return weiter(url, "/kontakt/danke");
  // Optionales Zeitfeld (falls die Seite später ein Skript bekommt); ohne es zählt nur das versteckte Feld.
  const t = Number(form.get("t"));
  if (t && Date.now() - t < 3000) return weiter(url, "/kontakt/danke");

  const d = {
    name: oneLine(clean(form.get("name"), MAX.name)),
    email: oneLine(clean(form.get("email"), MAX.email)),
    firma: oneLine(clean(form.get("firma"), MAX.firma)),
    anliegen: oneLine(clean(form.get("anliegen"), MAX.anliegen)),
    nachricht: clean(form.get("nachricht"), MAX.nachricht),
  };
  if (!ANLIEGEN.includes(d.anliegen)) d.anliegen = "Sonstiges";
  if (!d.name || !isMail(d.email) || d.nachricht.length < 10 || form.get("einwilligung") !== "ja") {
    const fehlt = [!d.name && "name", !isMail(d.email) && "email", d.nachricht.length < 10 && "nachricht", form.get("einwilligung") !== "ja" && "einwilligung"].filter(Boolean);
    console.warn("Formular unvollständig", fehlt);
    return fehler(url, "eingabe: " + fehlt.join(", "));
  }

  const text =
    `Neue Nachricht über das Kontaktformular auf paul-jaekel.de\n\n` +
    `Anliegen: ${d.anliegen}\nName: ${d.name}\nE-Mail: ${d.email}\n` +
    (d.firma ? `Firma: ${d.firma}\n` : "") +
    `\n${d.nachricht}\n\n— Antworten geht direkt an ${d.email}.`;
  const html =
    `<p><b>Anliegen:</b> ${esc(d.anliegen)}<br><b>Name:</b> ${esc(d.name)}<br>` +
    `<b>E-Mail:</b> ${esc(d.email)}` + (d.firma ? `<br><b>Firma:</b> ${esc(d.firma)}` : "") +
    `</p><p style="white-space:pre-wrap">${esc(d.nachricht)}</p>`;

  try {
    const roh = mime({
      from: env.KONTAKT_VON,
      to: env.KONTAKT_AN,
      replyTo: d.email,
      subject: `Kontakt: ${d.anliegen} von ${d.name}`,
      text,
      html,
    });
    // Doppelte Absendung (zweimal getippt, Browser wiederholt die Anfrage) nur einmal verschicken:
    // gleiche Nachricht innerhalb von 2 Minuten wird über den Cache erkannt.
    const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${d.email}\n${d.anliegen}\n${d.nachricht}`));
    const schluessel = new Request(new URL("/kontakt/_gesendet/" + [...new Uint8Array(hash)].map((b) => b.toString(16).padStart(2, "0")).join(""), url));
    const cache = caches.default;
    if (await cache.match(schluessel)) return weiter(url, "/kontakt/danke");
    await cache.put(schluessel, new Response("1", { headers: { "Cache-Control": "max-age=120" } }));
    await env.EMAIL.send(new EmailMessage(env.KONTAKT_VON, env.KONTAKT_AN, roh));
  } catch (e) {
    console.error("Mailversand fehlgeschlagen", e);
    return fehler(url, "versand: " + (e && e.message ? e.message : String(e)));
  }
  return weiter(url, "/kontakt/danke");
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/kontakt/senden") {
      if (request.method !== "POST") return weiter(url, "/kontakt/");
      return senden(request, env);
    }
    if (url.pathname.startsWith("/kontakt/fehler") && url.searchParams.has("grund")) {
      const seite = await env.ASSETS.fetch(new Request(new URL("/kontakt/fehler", url), request));
      const grund = url.searchParams.get("grund").slice(0, 200);
      return new HTMLRewriter()
        .on("main", { element(el) { el.append(`<p class="meta">Technischer Grund: <code>${esc(grund)}</code></p>`, { html: true }); } })
        .transform(seite);
    }
    return env.ASSETS.fetch(request);
  },
};
