// Adds an email to the waitlist after checking for bots.
// Public on purpose: it can only add an email, never read the list.
// Set the TURNSTILE_SECRET_KEY secret to also require Cloudflare's bot check.

const CORS = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'content-type, apikey',
  'Access-Control-Allow-Methods': 'POST, OPTIONS',
}
const MAX_BODY = 8_000

const reply = (status: number, body: Record<string, unknown>) =>
  Response.json(body, { status, headers: CORS })

function secretKey(): string {
  const keys = JSON.parse(Deno.env.get('SUPABASE_SECRET_KEYS') ?? '{}')
  return keys.default ?? Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!
}

async function keyedHash(value: string, key: string): Promise<string> {
  const enc = new TextEncoder()
  const k = await crypto.subtle.importKey('raw', enc.encode(key), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'])
  const sig = new Uint8Array(await crypto.subtle.sign('HMAC', k, enc.encode(value)))
  return Array.from(sig, b => b.toString(16).padStart(2, '0')).join('')
}

async function isHuman(token: unknown, secret: string, ip: string): Promise<boolean> {
  if (typeof token !== 'string' || !token) return false
  const r = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', {
    method: 'POST',
    body: new URLSearchParams({ secret, response: token, remoteip: ip }),
  })
  return (await r.json()).success === true
}

Deno.serve(async req => {
  if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS })
  if (req.method !== 'POST') return reply(405, { error: 'method' })

  try {
    const text = await req.text()
    if (text.length > MAX_BODY) return reply(413, { error: 'too_large' })
    let body: Record<string, unknown>
    try {
      body = JSON.parse(text) ?? {}
    } catch {
      return reply(400, { error: 'json' })
    }

    // Only bots fill in the hidden field. Don't tell them it failed.
    if (body.website) return reply(200, { ok: true })

    const email = String(body.email ?? '').trim().toLowerCase()
    const source = String(body.source ?? '').slice(0, 40)
    if (email.length > 254 || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return reply(400, { error: 'email' })

    const ip = req.headers.get('cf-connecting-ip')
      ?? req.headers.get('x-forwarded-for')?.split(',')[0].trim() ?? 'unknown'

    const turnstile = Deno.env.get('TURNSTILE_SECRET_KEY')
    if (turnstile && !(await isHuman(body.token, turnstile, ip))) return reply(403, { error: 'bot_check' })

    const key = secretKey()
    const r = await fetch(`${Deno.env.get('SUPABASE_URL')}/rest/v1/rpc/join_waitlist`, {
      method: 'POST',
      headers: { apikey: key, 'Content-Type': 'application/json', ...(key.startsWith('eyJ') && { Authorization: `Bearer ${key}` }) },
      body: JSON.stringify({ p_email: email, p_source: source, p_ip_hash: await keyedHash(ip, key) }),
    })
    if (!r.ok) throw new Error(`database ${r.status}: ${await r.text()}`)
    return (await r.json()) ? reply(200, { ok: true }) : reply(429, { error: 'too_many' })
  } catch (e) {
    console.error(e)
    return reply(500, { error: 'server' })
  }
})

