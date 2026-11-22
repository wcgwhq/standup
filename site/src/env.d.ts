/// <reference types="astro/client" />

interface Window {
  /** Microsoft Clarity's queue function; absent where Clarity is not loaded. */
  clarity?: (...args: unknown[]) => void;
  /** Google Consent Mode v2 queue function for GTM; absent where GTM is not loaded. */
  gtag?: (...args: unknown[]) => void;
}
