import { useState, useEffect } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Music, FolderPlus, Search, Filter, Download, FileText, ChevronLeft, ChevronRight, Grid, List } from 'lucide-react'
import { Header, Footer } from '../components/layout'
import { Button, Badge, Input, Card } from '../components/ui'
import { useAuth, useRequireAuth } from '../hooks'
import { api, type LibraryItem } from '../lib/api'
import { cn, formatRelativeTime } from '../lib/utils'
import { PDFViewer } from '../components/result'

export function LibraryPage() {
  const { user, isAuthenticated } = useRequireAuth()
  const navigate = useNavigate()

  const [items, setItems] = useState<LibraryItem[]>([])
  const [folders, setFolders] = useState<FolderResponse[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [selectedFolder, setSelectedFolder] = useState<string | null>(null)
  const [currentPage, setCurrentPage] = useState(1)
  const [totalPages, setTotalPages] = useState(1)
  const [totalItems, setTotalItems] = useState(0)
  const [viewMode, setViewMode] = useState<'grid' | 'list'>('grid')
  const [showFolderModal, setShowFolderModal] = useState(false)
  const [newFolderName, setNewFolderName] = useState('')

  const ITEMS_PER_PAGE = 12

  const fetchLibrary = async () => {
    try {
      setLoading(true)
      const response = await api.listLibrary({
        folder_id: selectedFolder || undefined,
        search: search || undefined,
        limit: ITEMS_PER_PAGE,
        offset: (currentPage - 1) * ITEMS_PER_PAGE,
      })
      setItems(response.items)
      setTotalItems(response.total)
      setTotalPages(Math.ceil(response.total / ITEMS_PER_PAGE))
    } catch (e) {
      console.error('Failed to fetch library:', e)
    } finally {
      setLoading(false)
    }
  }

  const fetchFolders = async () => {
    try {
      const response = await api.listFolders()
      setFolders(response)
    } catch (e) {
      console.error('Failed to fetch folders:', e)
    }
  }

  useEffect(() => {
    fetchLibrary()
    fetchFolders()
  }, [currentPage, search, selectedFolder])

  const handleDelete = async (jobId: string) => {
    if (!confirm('Delete this score from your library? This cannot be undone.')) return
    try {
      await api.deleteLibraryItem(jobId)
      setItems((prev) => prev.filter((item) => item.job_id !== jobId))
      setTotalItems((prev) => prev - 1)
    } catch (e) {
      alert('Failed to delete item')
    }
  }

  const handleCreateFolder = async () => {
    if (!newFolderName.trim()) return
    try {
      await api.createFolder({ name: newFolderName.trim() })
      setShowFolderModal(false)
      setNewFolderName('')
      fetchFolders()
    } catch (e) {
      alert('Failed to create folder')
    }
  }

  if (!isAuthenticated) {
    return null // useRequireAuth handles redirect
  }

  return (
    <div className="min-h-screen flex flex-col bg-paper">
      <Header />

      <main className="flex-1">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-8">
          {/* Header */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-8">
            <div>
              <h1 className="text-h2 font-semibold text-ink">My Library</h1>
              <p className="text-ink-muted mt-1">Your restored scores, organized</p>
            </div>
            <div className="flex items-center gap-3">
              <Button variant="secondary" onClick={() => navigate('/upload')}>
                <Music className="w-4 h-4" />
                <span>New Restoration</span>
              </Button>
              <Button onClick={() => setShowFolderModal(true)}>
                <FolderPlus className="w-4 h-4" />
                <span>New Folder</span>
              </Button>
            </div>
          </div>

          {/* Search & Filters */}
          <Card className="mb-6">
            <CardContent className="p-4">
              <div className="flex flex-col sm:flex-row gap-4">
                <div className="relative flex-1">
                  <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-ink-muted" />
                  <input
                    type="text"
                    placeholder="Search scores..."
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value)
                      setCurrentPage(1)
                    }}
                    className="form-input pl-10"
                  />
                </div>
                <div className="flex items-center gap-2">
                  <select
                    value={selectedFolder || ''}
                    onChange={(e) => {
                      setSelectedFolder(e.target.value || null)
                      setCurrentPage(1)
                    }}
                    className="form-select w-48"
                  >
                    <option value="">All Folders</option>
                    {folders.map((folder) => (
                      <option key={folder.id} value={folder.id}>{folder.name}</option>
                    ))}
                  </select>
                  <Button variant="ghost" size="sm" onClick={() => setViewMode('grid')} aria-label="Grid view">
                    <Grid className="w-5 h-5" />
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => setViewMode('list')} aria-label="List view">
                    <List className="w-5 h-5" />
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Results */}
          {loading ? (
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
              {[...Array(8)].map((_, i) => (
                <Card key={i} variant="interactive" className="animate-pulse">
                  <CardContent className="p-0">
                    <div className="aspect-[4/3] skeleton bg-line/30" />
                    <div className="p-4 space-y-3">
                      <div className="h-5 w-3/4 skeleton" />
                      <div className="h-4 w-1/2 skeleton" />
                      <div className="h-4 w-1/3 skeleton" />
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          ) : items.length === 0 ? (
            <div className="text-center py-16 animate-fade-in">
              <Music className="w-16 h-16 text-line mx-auto mb-4" />
              <h2 className="font-serif text-xl font-semibold text-ink mb-2">No scores yet</h2>
              <p className="text-ink-muted mb-6">
                {search ? 'No scores match your search.' : 'Start by restoring your first piece of sheet music.'}
              </p>
              <Link to="/upload">
                <Button variant="primary" size="lg">
                  <Music className="w-5 h-5" />
                  Restore Your First Score
                </Button>
              </Link>
            </div>
          ) : (
            <>
              {viewMode === 'grid' ? (
                <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
                  {items.map((item, index) => (
                    <LibraryItemCard key={item.job_id} item={item} onDelete={handleDelete} index={index} />
                  ))}
                </div>
              ) : (
                <div className="space-y-0">
                  {items.map((item, index) => (
                    <LibraryItemRow key={item.job_id} item={item} onDelete={handleDelete} index={index} />
                  ))}
                </div>
              )}

              {/* Pagination */}
              {totalPages > 1 && (
                <div className="flex items-center justify-center gap-2 mt-8 animate-fade-in">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                    disabled={currentPage === 1}
                    aria-label="Previous page"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </Button>
                  <span className="text-sm text-ink-muted px-4">
                    Page {currentPage} of {totalPages} ({totalItems} items)
                  </span>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                    disabled={currentPage === totalPages}
                    aria-label="Next page"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </Button>
                </div>
              )}
            </>
          )}

          {/* New Folder Modal */}
          {showFolderModal && (
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-ink/60 backdrop-blur-sm animate-fade-in">
              <Card className="w-full max-w-md animate-scale-in">
                <CardHeader>
                  <CardTitle>Create New Folder</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <Input
                    label="Folder Name"
                    value={newFolderName}
                    onChange={(e) => setNewFolderName(e.target.value)}
                    placeholder="e.g., Jazz Standards"
                    autoFocus
                  />
                  <div className="flex justify-end gap-2">
                    <Button variant="secondary" onClick={() => setShowFolderModal(false)}>Cancel</Button>
                    <Button onClick={handleCreateFolder}>Create</Button>
                  </div>
                </CardContent>
              </Card>
            </div>
          )}
        </div>
      </main>

      <Footer />
    </div>
  )
}

function LibraryItemCard({ item, onDelete, index }: { item: LibraryItem; onDelete: (id: string) => void; index: number }) {
  return (
    <Card variant="interactive" className="flex flex-col h-full animate-slide-up" style={{ animationDelay: `${index * 50}ms` }}>
      {item.pdf_url && (
        <Link to={`/result/${item.job_id}`} className="block aspect-[4/3] overflow-hidden">
          <PDFViewer url={item.pdf_url} className="h-full" initialScale={0.8} />
        </Link>
      )}
      <CardContent className="p-4 flex-1 flex flex-col">
        <div className="flex items-start justify-between gap-2 mb-2">
          <h3 className="font-serif font-semibold text-ink truncate">{item.title}</h3>
          <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity duration-200">
            <Button variant="ghost" size="icon-sm" onClick={(e) => { e.preventDefault(); window.open(item.pdf_url!, '_blank') }} aria-label="View PDF">
              <FileText className="w-4 h-4" />
            </Button>
            <Button variant="ghost" size="icon-sm" onClick={(e) => { e.preventDefault(); window.open(item.xml_url!, '_blank') }} aria-label="Download MusicXML">
              <Download className="w-4 h-4" />
            </Button>
          </div>
        </div>
        {item.composer && <p className="text-sm text-ink-muted mb-2">{item.composer}</p>}
        <div className="flex flex-wrap gap-1.5 mb-3">
          <Badge variant="info">{item.page_count || '?'} pages</Badge>
          {item.tags.map((tag) => (
            <Badge key={tag} variant="neutral">{tag}</Badge>
          ))}
        </div>
        <div className="mt-auto pt-3 border-t border-line flex items-center justify-between text-xs text-ink-muted">
          <span>{formatRelativeTime(item.created_at)}</span>
          <Button variant="ghost" size="icon-sm" onClick={(e) => { e.stopPropagation(); onDelete(item.job_id) }} aria-label="Delete">
            <Trash2 className="w-4 h-4" />
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

function LibraryItemRow({ item, onDelete, index }: { item: LibraryItem; onDelete: (id: string) => void; index: number }) {
  return (
    <Card variant="interactive" className="py-3 px-4 animate-slide-up" style={{ animationDelay: `${index * 50}ms` }}>
      <div className="flex items-center gap-4">
        <div className="w-16 h-12 rounded-lg bg-sage flex items-center justify-center flex-shrink-0">
          <Music className="w-6 h-6 text-[#24382E]" />
        </div>
        <div className="flex-1 min-w-0">
          <Link to={`/result/${item.job_id}`} className="font-medium text-ink hover:text-brass truncate block">
            {item.title}
          </Link>
          <div className="flex items-center gap-3 text-sm text-ink-muted mt-1">
            {item.composer && <span>{item.composer}</span>}
            <Badge variant="info">{item.page_count || '?'} pages</Badge>
            <span>{formatRelativeTime(item.created_at)}</span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="icon-sm" onClick={() => window.open(item.pdf_url!, '_blank')} aria-label="View PDF">
            <FileText className="w-4 h-4" />
          </Button>
          <Button variant="ghost" size="icon-sm" onClick={() => window.open(item.xml_url!, '_blank')} aria-label="Download MusicXML">
            <Download className="w-4 h-4" />
          </Button>
          <Button variant="ghost" size="icon-sm" onClick={() => onDelete(item.job_id)} aria-label="Delete">
            <Trash2 className="w-4 h-4" />
          </Button>
        </div>
      </div>
    </Card>
  )
}