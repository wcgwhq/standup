/** JSON for a <script> block: "<" escaped so no string can close the tag. */
export const jsonLd = (value: unknown) => JSON.stringify(value).replace(/</g, '\\u003c');

export function canonicalUrl(path: string, site: URL) {
  const url = new URL(path, site);
  url.search = '';
  url.hash = '';
  // trailingSlash: 'always'
  if (!url.pathname.endsWith('/')) url.pathname += '/';
  return url.href;
}

export const absolute = (path: string, site: URL) => new URL(path, site).href;

export const websiteId = (site: URL) => absolute('/#website', site);
export const organizationId = (site: URL) => absolute('/#organization', site);

export type GraphNode = Record<string, unknown>;

/** What the plugin is, for crawlers and agents: free, MIT, runs on the visitor's machine. */
export const softwareNode = (
  site: URL,
  details: { name: string; description: string; version: string; repo: string },
): GraphNode => ({
  '@type': 'SoftwareApplication',
  '@id': absolute('/#software', site),
  name: details.name,
  description: details.description,
  applicationCategory: 'DeveloperApplication',
  operatingSystem: 'macOS, Linux',
  softwareRequirements: 'Python 3.9 or later, git',
  softwareVersion: details.version,
  license: 'https://opensource.org/licenses/MIT',
  isAccessibleForFree: true,
  downloadUrl: details.repo,
  sameAs: details.repo,
  author: { '@id': organizationId(site) },
  offers: { '@type': 'Offer', price: '0', priceCurrency: 'USD' },
});

/** Home, then each crumb, the last one being the page itself (no item). */
export const breadcrumbNode = (crumbs: { name: string; item?: string }[]): GraphNode => ({
  '@type': 'BreadcrumbList',
  itemListElement: crumbs.map((crumb, index) => ({
    '@type': 'ListItem',
    position: index + 1,
    name: crumb.name,
    ...(crumb.item && { item: crumb.item }),
  })),
});
