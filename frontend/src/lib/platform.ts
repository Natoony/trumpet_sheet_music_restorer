/** Everything that differs between a browser and the iOS app. */
import { KeychainAccess, SecureStorage } from '@aparajita/capacitor-secure-storage'
import { Capacitor } from '@capacitor/core'
import { Directory, Filesystem } from '@capacitor/filesystem'
import { Share } from '@capacitor/share'
import type { Instrument } from './instruments'

export const isNative = Capacitor.isNativePlatform()

const SERVER = (import.meta.env.VITE_SERVER_URL ?? '').replace(/\/+$/, '')

/** False in an iOS build that was made without VITE_SERVER_URL. */
export const hasServer = !isNative || SERVER !== ''

/** Turns a server path into a full address. Addresses that are already full stay as they are. */
export const serverUrl = (path: string) => new URL(path, SERVER || window.location.origin).href

const TOKEN = 'refresh_token'

/** The iOS app keeps its session in the keychain. Browsers use a cookie that scripts cannot read. */
export const nativeSession = {
  get: async () => (await SecureStorage.get(TOKEN)) as string | null,
  set: (token: string) => SecureStorage.set(TOKEN, token, false, false, KeychainAccess.whenUnlockedThisDeviceOnly),
  clear: async () => {
    await SecureStorage.remove(TOKEN)
  },
}

export const safeFilename = (title: string, extension: string) =>
  `${title.replace(/[^\p{L}\p{N} _-]+/gu, '').trim().slice(0, 100) || 'Score'}.${extension}`

export const partFilename = (title: string, instrument: Instrument, extension: string) =>
  safeFilename(`${title} - ${instrument.name.replace('♭', 'b')}`, extension)

const toBase64 = (blob: Blob) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1])
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(blob)
  })

/** Downloads a file in a browser, and opens the share sheet in the app. */
export async function saveFile(blob: Blob, filename: string) {
  if (isNative) {
    const { uri } = await Filesystem.writeFile({
      path: filename,
      data: await toBase64(blob),
      directory: Directory.Cache,
    })
    try {
      await Share.share({ files: [uri] })
    } catch (error) {
      // Closing the share sheet counts as an error, and is not one.
      if (!/cancel/i.test(String(error))) throw error
    }
    return
  }
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000)
}
