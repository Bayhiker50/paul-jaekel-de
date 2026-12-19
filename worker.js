// Kontaktformular für paul-jaekel.de
// Nimmt POST /kontakt/senden entgegen und schickt die Nachricht per Cloudflare-Mail an Paul.
// Alle anderen Anfragen liefern die statischen Dateien aus.

const MAX = { name: 200, email: 200, firma: 200, anliegen: 100, nachricht: 5000 };
const ANLIEGEN = ["Erstgespräch", "Workshop", "Vortrag", "Frage zu einem Beitrag", "Sonstiges"];

function clean(v, max) {
  return String(v ?? "").replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, "").trim().slice(0, max);
}
const oneLine = (s) => s.replace(/[\r\n]+/g, " ");
const isMail = (s) => /^[^\s@<>"]+@[^\s@<>"]+\.[^\s@<>"]+$/.test(s);
const esc = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const weiter = (url, ziel) => Response.redirect(new URL(ziel, url).toString(), 303);

async function senden(request, env) {
  const url = new URL(request.url);
  let form;
  try { form = await request.formData(); } catch { return weiter(url, "/kontakt/fehler"); }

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
    return weiter(url, "/kontakt/fehler");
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
    await env.EMAIL.send({
      to: env.KONTAKT_AN,
      from: env.KONTAKT_VON,
      replyTo: d.email,
      subject: `Kontakt: ${d.anliegen} von ${d.name}`,
      text,
      html,
    });
  } catch (e) {
    console.error("Mailversand fehlgeschlagen", e);
    return weiter(url, "/kontakt/fehler");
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
    return env.ASSETS.fetch(request);
  },
};
