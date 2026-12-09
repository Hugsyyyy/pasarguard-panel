import { useQuery } from '@tanstack/react-query'

interface Release {
  version: string
  url: string
  isPrerelease?: boolean
  /** pengu: a build from our own Xray fork (tag vX.Y.Z-pengu.N) */
  isPengu?: boolean
}

interface CachedReleases {
  releases: Release[]
  timestamp: number
}

interface XrayReleaseResult {
  latestVersion: string | null
  releaseUrl: string | null
  versions: Release[]
  isLoading: boolean
  hasUpdate: (currentVersion: string | null) => boolean
  /** pengu: releases of our Xray fork, newest first */
  penguVersions: Release[]
  latestPenguVersion: string | null
  /** pengu: the newest version of the same line (pengu or official) as currentVersion */
  latestFor: (currentVersion: string | null | undefined) => string | null
}

const GITHUB_API_URL = 'https://api.github.com/repos/XTLS/Xray-core/releases?per_page=15'
const CACHE_KEY = 'pg_xray_releases'
const CACHE_DURATION = 10 * 60 * 1000

// pengu: our Xray fork. Its builds report X.Y.(Z*1000+N) for release vX.Y.Z-pengu.N
// (the node reads only X.Y.Z from `xray version`), and the panel asks a node for one
// as vX.Y.Z-pengu.N; the backend sends it on as vX.Y.(Z*1000+N).
export const PENGU_XRAY_REPO = 'Hugsyyyy/Xray-core'
const PENGU_API_URL = `https://api.github.com/repos/${PENGU_XRAY_REPO}/releases?per_page=15`
const PENGU_CACHE_KEY = 'pg_pengu_xray_releases'
const PENGU_WIRE_FACTOR = 1000
const PENGU_TAG = /^v?(\d+)\.(\d+)\.(\d+)-pengu\.(\d+)$/

/** "26.10.31002" (as a pengu node reports it) -> "26.10.31-pengu.2"; anything else unchanged. */
export function displayXrayVersion<T extends string | null | undefined>(version: T): T | string {
  if (!version) return version
  const match = /^v?(\d+)\.(\d+)\.(\d+)$/.exec(version.trim())
  if (!match) return version
  const patch = Number(match[3])
  if (patch < PENGU_WIRE_FACTOR) return version
  return `${match[1]}.${match[2]}.${Math.floor(patch / PENGU_WIRE_FACTOR)}-pengu.${patch % PENGU_WIRE_FACTOR}`
}

export function isPenguXrayVersion(version: string | null | undefined): boolean {
  return !!version && PENGU_TAG.test(String(displayXrayVersion(version.trim())))
}

function compareVersions(current: string, latest: string): number {
  const currentParts = current
    .trim()
    .replace(/^v/i, '')
    .split(/[\.-]/)
    .filter(p => !isNaN(Number(p)))
    .map(Number)
  const latestParts = latest
    .trim()
    .replace(/^v/i, '')
    .split(/[\.-]/)
    .filter(p => !isNaN(Number(p)))
    .map(Number)

  for (let i = 0; i < Math.max(currentParts.length, latestParts.length); i++) {
    const curr = currentParts[i] || 0
    const lat = latestParts[i] || 0
    if (curr < lat) return -1
    if (curr > lat) return 1
  }
  return 0
}

function getCached(cacheKey: string = CACHE_KEY): CachedReleases | null {
  try {
    const cached = localStorage.getItem(cacheKey)
    if (!cached) return null
    return JSON.parse(cached)
  } catch {
    return null
  }
}

function setCache(releases: Release[], cacheKey: string = CACHE_KEY): void {
  try {
    const data: CachedReleases = { releases, timestamp: Date.now() }
    localStorage.setItem(cacheKey, JSON.stringify(data))
  } catch {
    return
  }
}

async function fetchXrayReleases(): Promise<Release[]> {
  return fetchReleases(GITHUB_API_URL, CACHE_KEY, false)
}

// pengu: only the vX.Y.Z-pengu.N releases of our fork
async function fetchPenguXrayReleases(): Promise<Release[]> {
  return fetchReleases(PENGU_API_URL, PENGU_CACHE_KEY, true)
}

async function fetchReleases(url: string, cacheKey: string, pengu: boolean): Promise<Release[]> {
  const cached = getCached(cacheKey)
  if (cached && Date.now() - cached.timestamp < CACHE_DURATION) {
    return cached.releases
  }

  try {
    const response = await fetch(url, {
      referrerPolicy: 'no-referrer',
      credentials: 'omit',
      headers: { Accept: 'application/vnd.github.v3+json' },
    })

    if (!response.ok) {
      return cached?.releases || []
    }

    const data = await response.json()
    const releases: Release[] = data
      .filter((release: any) => !release.draft)
      .map((release: any) => ({
        version: release.tag_name?.trim().replace(/^v/i, '') || '',
        url: release.html_url || '',
        isPrerelease: !!release.prerelease,
      }))
      .filter((r: Release) => r.version)
      .filter((r: Release) => !pengu || PENGU_TAG.test(r.version))
      .map((r: Release) => (pengu ? { ...r, isPengu: true } : r))

    if (releases.length > 0) setCache(releases, cacheKey)
    return releases
  } catch {
    return cached?.releases || []
  }
}

export function useXrayReleases(): XrayReleaseResult {
  const { data, isLoading } = useQuery({
    queryKey: ['github-xray-releases'],
    queryFn: fetchXrayReleases,
    staleTime: CACHE_DURATION,
    gcTime: CACHE_DURATION * 2,
    refetchOnWindowFocus: false,
    refetchOnMount: false,
    refetchInterval: CACHE_DURATION,
    retry: 1,
  })

  const { data: penguData } = useQuery({
    queryKey: ['github-pengu-xray-releases'],
    queryFn: fetchPenguXrayReleases,
    staleTime: CACHE_DURATION,
    gcTime: CACHE_DURATION * 2,
    refetchOnWindowFocus: false,
    refetchOnMount: false,
    refetchInterval: CACHE_DURATION,
    retry: 1,
  })

  const releases = data || []
  const latestOfficialRelease = releases.find(r => !r.isPrerelease)
  const latestVersion = latestOfficialRelease?.version || null
  const releaseUrl = latestOfficialRelease?.url || null
  const penguVersions = penguData || []
  const latestPenguVersion = penguVersions.find(r => !r.isPrerelease)?.version || null

  // pengu: a node on our build is compared with our newest build, not with official Xray
  const latestFor = (currentVersion: string | null | undefined) => (isPenguXrayVersion(currentVersion) ? latestPenguVersion : latestVersion)

  const hasUpdate = (currentVersion: string | null) => {
    const latest = latestFor(currentVersion)
    if (!currentVersion || !latest) return false
    const cleanCurrent = String(displayXrayVersion(currentVersion.trim())).replace(/^v/i, '')
    const cleanLatest = latest.trim().replace(/^v/i, '')
    return compareVersions(cleanCurrent, cleanLatest) < 0
  }

  return {
    latestVersion,
    releaseUrl,
    versions: releases,
    isLoading,
    hasUpdate,
    penguVersions,
    latestPenguVersion,
    latestFor,
  }
}
