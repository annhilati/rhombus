import { useEffect, useMemo, useState, useRef, useCallback } from 'react'

import Sidebar from './components/Sidebar'
import Resizer from './components/Resizer'
import Workspace, { WorkspaceRef } from './components/Workspace'
import DensityGraphVisualizer from './components/DensityGraphVisualizer'

import { watchPreview } from './lib/api'
import { fileKey } from './lib/registry'
import { buildTree } from './lib/tree'
import { useLocalStorage } from './lib/storage'
import { fetchVanillaData } from './lib/deepslate'
import type { RhombusContextFile } from './types'

/**
 * The main application component that manages state for loaded files, selected files,
 * UI layout configurations (like resizer widths), and handles live-reloading via SSE.
 */
export default function App() {
    const [endpoint, setEndpoint]               = useLocalStorage<string>('rhombus.endpoint', import.meta.env.VITE_PREVIEW_ENDPOINT || window.location.origin)
    const [selectedFileKey, setSelectedFileKey] = useLocalStorage<string | null>('rhombus.selectedKey', null)
    const [files, setFiles]                     = useState<RhombusContextFile[]>([])
    const [connected, setConnected]             = useState(true)
    const [status, setStatus]                   = useState<'loading' | 'ready' | 'error'>('loading')
    const [error, setError]                     = useState<string | null>(null)

    const [showGraphVisualizer, setShowGraphVisualizer] = useState(false)

    const [sidebarWidth, setSidebarWidth] = useLocalStorage('rhombus.sidebarWidth', 320)
    const [toastMessage, setToastMessage] = useState<string | null>(null)
    const toastTimeout = useRef<number | null>(null)
    const workspaceRef = useRef<WorkspaceRef>(null)

    /** Displays a toast for a duration of given milliseconds. */
    const showToast = useCallback((message: string, duration = 3000) => {
        setToastMessage(message)

        if (toastTimeout.current) {
            window.clearTimeout(toastTimeout.current)
        }

        toastTimeout.current = window.setTimeout(() => {
            setToastMessage(null)
            toastTimeout.current = null
        }, duration)
    }, [])

    useEffect(() => {
        let cancelled = false

        // A slow vanilla download should not block snapshots or rebuild errors.
        queueMicrotask(() => {
            if (cancelled) return
            fetchVanillaData().then(() => {
                if (!cancelled) setFiles(current => current.length ? [...current] : current)
            }).catch(() => {
                if (!cancelled) showToast('Failed fetching vanilla resources from Misode.')
            })
        })
        return () => { cancelled = true }
    }, [showToast])

    useEffect(() => {
        setFiles([])
        setConnected(true)
        setStatus('loading')
        setError(null)
        let loaded = false

        return watchPreview(endpoint, ({ files, error }) => {
            if (error) {
                if (files.length) setFiles(files)
                setStatus('error')
            } else {
                setFiles(files)
                if (loaded) showToast('Preview updated')
                loaded = true
                setStatus('ready')
            }
            setError(error)
        }, message => {
            setStatus('error')
            setError(message)
        }, setConnected)
    }, [endpoint, showToast])

    useEffect(() => {
        const handleKeyDown = (e: KeyboardEvent) => {
            if (e.ctrlKey && (e.key === 'g' || e.key === 'd')) {
                e.preventDefault()
                setShowGraphVisualizer(prev => !prev)
            }
        }
        window.addEventListener('keydown', handleKeyDown)
        return () => window.removeEventListener('keydown', handleKeyDown)
    }, [])

    const fileTree = useMemo(() => buildTree(files), [files])

    const selectedFile = useMemo(() => files.find((file) => fileKey(file) === selectedFileKey) ?? files[0] ?? null, [files, selectedFileKey])

    return (
        <div className="app">
            <Sidebar 
                tree={fileTree} 
                selectedKey={selectedFileKey} 
                onSelectFile={(file, newTab = false) => {
                    setSelectedFileKey(fileKey(file))
                    workspaceRef.current?.openFile(file, newTab)
                }} 
                endpoint={endpoint}
                onChangeEndpoint={setEndpoint}
                width={sidebarWidth} 
            />
            <Resizer value={sidebarWidth} onChange={setSidebarWidth} min={200} max={850} />
            <main className="main-area">
                {status === 'loading' && <div className="status-banner">Loading files from {endpoint}...</div>}
                {!connected && !error && (
                    <div className="status-banner status-error" role="alert">
                        Live updates disconnected. The preview may be out of date.
                    </div>
                )}
                {status === 'error' && (
                    <div className="status-banner status-error" role="alert">
                        {files.length ? 'Showing the last successful preview. ' : 'Could not load files. '}{error}
                    </div>
                )}
                
                {(status === 'ready' || files.length > 0) && (
                    <Workspace ref={workspaceRef} files={files} selectedFile={selectedFile} onSelectFile={(f) => {
                        setSelectedFileKey(fileKey(f))
                        workspaceRef.current?.openFile(f, false)
                    }} />
                )}
            </main>

            {toastMessage && (
                <div className="toast-notification">
                    {toastMessage}
                </div>
            )}

            {showGraphVisualizer && selectedFile && selectedFile.registry.endsWith('density_function') && (
                <DensityGraphVisualizer
                    file={selectedFile}
                    contextFiles={files}
                    onClose={() => setShowGraphVisualizer(false)}
                />
            )}
        </div>
    )
}
