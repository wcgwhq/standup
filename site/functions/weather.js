// GET /weather: the sky and the town where the visitor is, for the sun dial and the lede.
// Cloudflare already works out a rough location for every request it serves (request.cf, from
// the IP address), with the town's name. Only those coordinates, rounded to about 10 km, go on
// to Open-Meteo, a free weather service with no key.
// GET /weather?lat=&lon= is the same for a place the visitor gave the browser leave to share.
// Those coordinates are rounded to about 1 km, and OpenStreetMap's Nominatim names the town.
// The browser talks to no one else, and nothing is stored.

// The current weather, as Open-Meteo reports it, for the dial and the lede ("1°C on a rainy
// Sunday") (a WMO weather code, the temperature in °C and
// the wind's gusts in km/h), folded into the eleven skies the dial can draw.
const HEAT = 32; // °C, clear or nearly
const GALE = 50; // km/h of gusts that turn rain into a storm and snow into a snowstorm
const sky = (code, temperature, gusts) => {
  const windy = gusts >= GALE;
  if (code >= 95) return windy ? 'storm' : 'thunder';
  if ((code >= 71 && code <= 77) || code === 85 || code === 86)
    return windy || code === 75 || code === 86 ? 'snowstorm' : 'snow';
  if ((code >= 51 && code <= 57) || code === 61 || code === 80) return windy ? 'storm' : 'drizzle';
  if ((code >= 63 && code <= 67) || code === 81 || code === 82) return windy ? 'storm' : 'rain';
  if (code === 45 || code === 48) return 'fog';
  if (code <= 2 && temperature >= HEAT) return 'heatwave';
  if (code <= 1) return 'clear';
  if (code === 2) return 'cloudy';
  if (code === 3) return 'overcast';
  return null;
};

// Where people read the temperature in °F: the United States and its territories, Liberia, the
// Bahamas, Belize, the Cayman Islands, Palau, Micronesia and the Marshall Islands. Everywhere
// else, and wherever the country is unknown, it is °C.
const FAHRENHEIT = new Set([
  'US',
  'PR',
  'GU',
  'VI',
  'AS',
  'MP',
  'UM',
  'LR',
  'BS',
  'BZ',
  'KY',
  'PW',
  'FM',
  'MH',
]);
const fahrenheit = (country) => FAHRENHEIT.has(String(country || '').toUpperCase());

// The town at a point, and its country, in English, as OpenStreetMap knows it. Nominatim asks every caller to
// say who it is; this is the site, never the visitor.
const town = async (lat, lon, origin) => {
  const url = `https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=10&accept-language=en&lat=${lat}&lon=${lon}`;
  try {
    const response = await fetch(url, {
      headers: { 'User-Agent': `Standup website (${origin})` },
      cf: { cacheTtl: 86400, cacheEverything: true },
    });
    if (!response.ok) return {};
    const data = await response.json();
    const a = data?.address ?? {};
    return {
      name: a.city || a.town || a.village || a.municipality || data?.name || null,
      country: a.country_code,
    };
  } catch {
    return {};
  }
};

const weather = async (lat, lon) => {
  const url = `https://api.open-meteo.com/v1/forecast?latitude=${lat.toFixed(1)}&longitude=${lon.toFixed(1)}&current=weather_code,temperature_2m,wind_gusts_10m`;
  try {
    const response = await fetch(url, { cf: { cacheTtl: 900, cacheEverything: true } });
    if (!response.ok) return {};
    const now = (await response.json())?.current ?? {};
    const temp = Number(now.temperature_2m);
    return {
      sky: sky(Number(now.weather_code), temp, Number(now.wind_gusts_10m)),
      temp: Number.isFinite(temp) ? Math.round(temp * 10) / 10 : null,
    };
  } catch {
    return {};
  }
};

const answer = (body) =>
  new Response(JSON.stringify(body), {
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      // The weather changes slowly, and the answer belongs to one visitor's place.
      'Cache-Control': 'private, max-age=900',
    },
  });

export async function onRequestGet({ request }) {
  const query = new URL(request.url).searchParams;
  const asked = [Number(query.get('lat')), Number(query.get('lon'))];
  const given = query.has('lat') && query.has('lon') && Math.abs(asked[0]) <= 90 && Math.abs(asked[1]) <= 180;
  if (given) {
    const [lat, lon] = asked.map((v) => Math.round(v * 100) / 100);
    const [now, place] = await Promise.all([weather(lat, lon), town(lat, lon, new URL(request.url).origin)]);
    return answer({
      sky: now.sky ?? null,
      temp: now.temp ?? null,
      fahrenheit: fahrenheit(place.country),
      place: place.name ?? null,
      lat,
      lon,
    });
  }
  const lat = Number(request.cf?.latitude);
  const lon = Number(request.cf?.longitude);
  const place = request.cf?.city || null;
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return answer({ sky: null, place });
  // Rounded to about 10 km, enough to know when the sun rises.
  const near = [lat, lon].map((v) => Math.round(v * 10) / 10);
  const now = await weather(lat, lon);
  return answer({
    sky: now.sky ?? null,
    temp: now.temp ?? null,
    fahrenheit: fahrenheit(request.cf?.country),
    place,
    lat: near[0],
    lon: near[1],
  });
}
