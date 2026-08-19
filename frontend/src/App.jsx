import { BrowserRouter, Routes, Route, Navigate, useNavigate, useParams, useSearchParams, Link } from 'react-router-dom'
import { useEffect, useState, createContext, useContext } from 'react'
import './App.css'

// ---------------------------------------------------------------------------
// Auth Context
// ---------------------------------------------------------------------------
export const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem('aabastore_user')
      return saved ? JSON.parse(saved) : null
    } catch {
      return null
    }
  })
  const [token, setToken] = useState(() => localStorage.getItem('aabastore_token') || '')

  const login = (userData, accessToken, refreshToken) => {
    setUser(userData)
    setToken(accessToken)
    localStorage.setItem('aabastore_user', JSON.stringify(userData))
    localStorage.setItem('aabastore_token', accessToken)
    if (refreshToken) localStorage.setItem('aabastore_refresh_token', refreshToken)
  }

  const logout = () => {
    setUser(null)
    setToken('')
    localStorage.removeItem('aabastore_user')
    localStorage.removeItem('aabastore_token')
    localStorage.removeItem('aabastore_refresh_token')
  }

  useEffect(() => {
    const handleSessionExpired = () => {
      logout()
      window.location.assign('/login?reason=session-expired')
    }
    window.addEventListener('aabastore:session-expired', handleSessionExpired)
    return () => window.removeEventListener('aabastore:session-expired', handleSessionExpired)
  }, [])

  return (
    <AuthContext.Provider value={{ user, token, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)

export const WishlistContext = createContext(null)

export function WishlistProvider({ children }) {
  const [items, setItems] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('aabastore_wishlist') || '[]')
    } catch {
      return []
    }
  })

  const toggle = (product) => {
    setItems(current => {
      const next = current.some(item => item.id === product.id)
        ? current.filter(item => item.id !== product.id)
        : [...current, product]
      localStorage.setItem('aabastore_wishlist', JSON.stringify(next))
      return next
    })
  }

  return (
    <WishlistContext.Provider value={{ items, toggle }}>
      {children}
    </WishlistContext.Provider>
  )
}

export const useWishlist = () => useContext(WishlistContext)

// ---------------------------------------------------------------------------
// Helper functions
// ---------------------------------------------------------------------------
const API_URL = '/api/v1'
let refreshPromise = null

function clearExpiredSession() {
  localStorage.removeItem('aabastore_user')
  localStorage.removeItem('aabastore_token')
  localStorage.removeItem('aabastore_refresh_token')
  window.dispatchEvent(new Event('aabastore:session-expired'))
}

async function parseResponse(resp) {
  const contentType = resp.headers.get('content-type') || ''
  if (!contentType.includes('application/json')) return null
  try {
    return await resp.json()
  } catch {
    return null
  }
}

async function refreshAccessToken() {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const refreshToken = localStorage.getItem('aabastore_refresh_token')
      if (!refreshToken) throw new Error('No refresh token')
      const resp = await fetch(`${API_URL}/auth/token/refresh/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh: refreshToken }),
      })
      const data = await parseResponse(resp)
      if (!resp.ok || !data?.access) throw new Error(data?.detail || 'Session expired')
      localStorage.setItem('aabastore_token', data.access)
      if (data.refresh) localStorage.setItem('aabastore_refresh_token', data.refresh)
      return data.access
    })().finally(() => {
      refreshPromise = null
    })
  }
  return refreshPromise
}

async function apiFetch(path, options = {}, hasRetried = false) {
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  }
  const authToken = localStorage.getItem('aabastore_token')
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`
  }
  const resp = await fetch(`${API_URL}${path}`, { ...options, headers })
  if (resp.status === 401 && !hasRetried && !path.includes('/auth/token/refresh/')) {
    try {
      await refreshAccessToken()
      return apiFetch(path, options, true)
    } catch {
      clearExpiredSession()
    }
  }
  const data = await parseResponse(resp)
  if (!resp.ok) {
    throw new Error(data?.detail || data?.message || 'Request failed')
  }
  return data
}

async function publicFetch(path) {
  const resp = await fetch(`${API_URL}${path}`)
  const data = await parseResponse(resp)
  if (!resp.ok) {
    throw new Error(data?.detail || data?.message || 'Request failed')
  }
  return data
}

function formatPrice(price) {
  if (price === null || price === undefined) return '₹0'
  const num = parseFloat(price)
  return `₹${num.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
}

// ---------------------------------------------------------------------------
// Layout Components
// ---------------------------------------------------------------------------
function Layout({ children }) {
  const { user, logout } = useAuth()
  const [search, setSearch] = useState('')
  const [searchCategory, setSearchCategory] = useState('all')
  const [suggestions, setSuggestions] = useState([])
  const [searchFocused, setSearchFocused] = useState(false)
  const [categories, setCategories] = useState([])
  const [accountOpen, setAccountOpen] = useState(false)
  const [wishlistOpen, setWishlistOpen] = useState(false)
  const [cartOpen, setCartOpen] = useState(false)
  const [cartPreview, setCartPreview] = useState(null)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const { items: wishlistItems } = useWishlist()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()

  useEffect(() => {
    publicFetch('/categories/')
      .then(d => setCategories(d.results || d || []))
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (!user) {
      setCartPreview(null)
      return undefined
    }
    let active = true
    apiFetch('/cart/')
      .then(data => {
        if (active) setCartPreview(data)
      })
      .catch(() => {
        if (active) setCartPreview(null)
      })
    return () => {
      active = false
    }
  }, [user])

  // Sync search input with URL query param
  useEffect(() => {
    const q = searchParams.get('q')
    if (q !== null) setSearch(q)
  }, [searchParams])

  useEffect(() => {
    const query = search.trim()
    if (query.length < 2) {
      setSuggestions([])
      return undefined
    }

    let active = true
    const timer = setTimeout(() => {
      publicFetch(`/products/?search=${encodeURIComponent(query)}&page_size=5`)
        .then(data => {
          if (active) setSuggestions(Array.isArray(data?.results) ? data.results : [])
        })
        .catch(() => {
          if (active) setSuggestions([])
        })
    }, 220)

    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [search])

  const handleSearch = (e) => {
    e.preventDefault()
    setSuggestions([])
    const categoryParam = searchCategory !== 'all' ? `&category=${searchCategory}` : ''
    navigate(`/?q=${encodeURIComponent(search)}${categoryParam}`)
  }

  const chooseSuggestion = (product) => {
    setSearch(product.name)
    setSuggestions([])
    navigate(`/?q=${encodeURIComponent(product.name)}`)
  }

  return (
    <div className="layout">
      <header className="header">
        <div className="header-top">
          <div className="header-inner">
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={() => setMobileNavOpen(open => !open)}
              aria-label={mobileNavOpen ? 'Close collections menu' : 'Open collections menu'}
            >
              {mobileNavOpen ? '×' : '☰'}
            </button>
            <h1 className="logo" onClick={() => navigate('/')}>Aabha<span>Store</span></h1>
            <form
              onSubmit={handleSearch}
              className="search-bar"
              onFocus={() => setSearchFocused(true)}
              onBlur={() => setTimeout(() => setSearchFocused(false), 150)}
            >
              <label className="search-category-wrap">
                <span className="sr-only">Search collection</span>
                <select value={searchCategory} onChange={e => setSearchCategory(e.target.value)} aria-label="Search collection">
                  <option value="all">Everything</option>
                  {categories.map(category => <option key={category.id} value={category.id}>{category.name}</option>)}
                </select>
              </label>
              <input
                type="text"
                placeholder="Find something worth keeping..."
                value={search}
                onChange={e => setSearch(e.target.value)}
                aria-label="Search products"
              />
              <button type="submit" aria-label="Search">⌕</button>
              {searchFocused && search.trim().length >= 2 && (
                <div className="search-suggestions">
                  {suggestions.length > 0 ? suggestions.map(product => (
                    <button
                      key={product.id}
                      type="button"
                      className="suggestion-item"
                      onMouseDown={e => e.preventDefault()}
                      onClick={() => chooseSuggestion(product)}
                    >
                      <span className="suggestion-mark" aria-hidden="true">◌</span>
                      <span className="suggestion-copy">
                        <strong>{product.name}</strong>
                        <small>{product.brand_name || 'Aabha edit'} · {formatPrice(product.min_price)}</small>
                      </span>
                      <span className="suggestion-arrow" aria-hidden="true">↗</span>
                    </button>
                  )) : (
                    <div className="suggestion-empty">Searching the shelves...</div>
                  )}
                </div>
              )}
            </form>
            <nav className="nav">
              <div className="account-menu action-item" onMouseEnter={() => setAccountOpen(true)} onMouseLeave={() => setAccountOpen(false)}>
                {user ? (
                  <>
                    <span className="account-trigger">
                      <span className="account-label">Welcome, {user.first_name || user.email.split('@')[0]}</span>
                      <span className="account-sub"><span className="nav-glyph" aria-hidden="true">👤</span> Your space</span>
                    </span>
                    {accountOpen && (
                      <div className="account-dropdown">
                        <Link to="/profile"><span className="menu-glyph" aria-hidden="true">◎</span> Profile</Link>
                        <Link to="/profile#addresses"><span className="menu-glyph" aria-hidden="true">⌖</span> Places</Link>
                        <Link to="/orders"><span className="menu-glyph" aria-hidden="true">◇</span> Purchases</Link>
                        <Link to="/cart"><span className="menu-glyph" aria-hidden="true">◌</span> Saved bag</Link>
                        <button onClick={logout} className="logout-btn"><span className="menu-glyph" aria-hidden="true">↪</span> Sign out</button>
                      </div>
                    )}
                  </>
                ) : (
                  <>
                    <span className="account-trigger" onClick={() => navigate('/login')}>
                      <span className="account-label">New here?</span>
                      <span className="account-sub"><span className="nav-glyph" aria-hidden="true">👤</span> Join Aabha</span>
                    </span>
                  </>
                )}
              </div>
              <div className="action-menu action-item" onMouseEnter={() => setWishlistOpen(true)} onMouseLeave={() => setWishlistOpen(false)}>
                <button type="button" className="action-trigger" onClick={() => setWishlistOpen(open => !open)} aria-label="Open wishlist">
                  <span className="action-icon" aria-hidden="true">♡</span>
                  {wishlistItems.length > 0 && <span className="action-badge">{wishlistItems.length}</span>}
                  <span className="action-text">Wishlist</span>
                </button>
                {wishlistOpen && (
                  <div className="action-window wishlist-window">
                    <div className="window-heading"><strong>Saved for later</strong><span>{wishlistItems.length} item{wishlistItems.length === 1 ? '' : 's'}</span></div>
                    {wishlistItems.length > 0 ? wishlistItems.slice(0, 3).map(item => (
                      <Link key={item.id} to={`/products/${item.id}`} className="window-item">
                        <span className="window-item-mark">♡</span>
                        <span><strong>{item.name}</strong><small>{formatPrice(item.min_price)}</small></span>
                      </Link>
                    )) : <p className="window-empty">Tap the heart on a piece to save it here.</p>}
                  </div>
                )}
              </div>
              <div className="action-menu action-item cart-menu" onMouseEnter={() => setCartOpen(true)} onMouseLeave={() => setCartOpen(false)}>
                <button type="button" className="action-trigger" onClick={() => setCartOpen(open => !open)} aria-label="Open cart">
                  <span className="action-icon" aria-hidden="true">🛒</span>
                  {(cartPreview?.item_count || 0) > 0 && <span className="action-badge">{cartPreview.item_count}</span>}
                  <span className="action-text">Cart</span>
                </button>
                {cartOpen && (
                  <div className="action-window cart-window">
                    {user ? (
                      <>
                        <div className="window-heading"><strong>Your cart</strong><span>{cartPreview?.item_count || 0} item{cartPreview?.item_count === 1 ? '' : 's'}</span></div>
                        {cartPreview?.items?.length > 0 ? cartPreview.items.slice(0, 3).map(item => (
                          <div key={item.id} className="window-item">
                            <span className="window-item-mark">▣</span>
                            <span><strong>{item.product_name}</strong><small>Qty {item.quantity} · {formatPrice(item.line_total)}</small></span>
                          </div>
                        )) : <p className="window-empty">Your cart is ready for its first find.</p>}
                        <div className="window-footer">
                          <span>Subtotal</span><strong>{formatPrice((cartPreview?.items || []).reduce((sum, item) => sum + parseFloat(item.line_total || 0), 0))}</strong>
                        </div>
                        <Link to="/cart" className="window-primary">Open cart</Link>
                      </>
                    ) : (
                      <div className="window-login"><strong>Your cart travels with your account.</strong><p>Sign in to see saved items and checkout.</p><Link to="/login" className="window-primary">Login / Sign up</Link></div>
                    )}
                  </div>
                )}
              </div>
            </nav>
          </div>
        </div>
        {categories.length > 0 && (
          <div className={`category-bar ${mobileNavOpen ? 'open' : ''}`}>
            <nav className="category-featured" aria-label="Featured collections">
              <Link to="/?q=men">Men</Link>
              <Link to="/?q=women">Women</Link>
              <Link to="/?sort=price_low">Deals</Link>
            </nav>
            <span className="category-divider" aria-hidden="true">|</span>
            <nav className="category-scroll" aria-label="Shop categories">
              {categories.map(cat => (
                <Link key={cat.id} to={`/?category=${cat.id}`}>{cat.name}</Link>
              ))}
            </nav>
          </div>
        )}
      </header>
      <main className="main">{children}</main>
      <footer className="footer">
        <div className="footer-inner">
          <div className="footer-col">
            <h4>The Aabha edit</h4>
            <a>About AabhaStore</a>
            <a>Our point of view</a>
            <a>Journal</a>
          </div>
          <div className="footer-col">
            <h4>Need a hand?</h4>
            <Link to="/profile">Your Account</Link>
            <Link to="/orders">Your Orders</Link>
            <a>Delivery notes</a>
            <Link to="/orders">Returns desk</Link>
          </div>
          <div className="footer-col">
            <h4>For makers & vendors</h4>
            <a>Sell with Aabha</a>
            <a>Partner with us</a>
            <a>How the marketplace works</a>
          </div>
          <div className="footer-col">
            <h4>Ways to pay</h4>
            <a>UPI</a>
            <a>Net Banking</a>
            <a>Credit / Debit Cards</a>
            <a>Payment questions</a>
          </div>
        </div>
        <div className="footer-bottom">
          <p>© 2026 AabhaStore Marketplace. All rights reserved.</p>
        </div>
      </footer>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Home / Product Listing
// ---------------------------------------------------------------------------
function HomePage() {
  const [products, setProducts] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [categories, setCategories] = useState([])
  const [searchParams, setSearchParams] = useSearchParams()
  const navigate = useNavigate()

  const q = searchParams.get('q') || ''
  const category = searchParams.get('category') || ''
  const sort = searchParams.get('sort') || ''

  useEffect(() => {
    let url = `${API_URL}/products/`
    const queryParams = []
    if (q) queryParams.push(`search=${encodeURIComponent(q)}`)
    if (category) queryParams.push(`category=${category}`)
    if (sort) queryParams.push(`sort=${sort}`)
    if (!q && !category) queryParams.push('page_size=100')
    if (queryParams.length) url += `?${queryParams.join('&')}`

    setLoading(true)
    publicFetch(url.replace(API_URL, ''))
      .then(d => setProducts(Array.isArray(d?.results) ? d.results : Array.isArray(d) ? d : []))
      .catch(err => setError(err.message))
      .finally(() => setLoading(false))
  }, [q, category, sort])

  useEffect(() => {
    publicFetch('/categories/')
      .then(d => setCategories(Array.isArray(d?.results) ? d.results : Array.isArray(d) ? d : []))
      .catch(err => setError(err.message))
  }, [])

  const updateParams = (key, value) => {
    const newParams = new URLSearchParams(searchParams)
    if (value) newParams.set(key, value)
    else newParams.delete(key)
    setSearchParams(newParams)
  }

  // Group products by category for the home page (when no filter is active)
  const groupedByCategory = !q && !category ? categories.map(cat => ({
    ...cat,
    products: products.filter(p => p.category === cat.id),
  })).filter(g => g.products.length > 0) : []

  return (
    <div className="home">
      {!q && !category && (
        <section className="hero">
          <div className="hero-content">
            <h2>Find your next favorite thing</h2>
            <p>A considered mix of useful, beautiful, and quietly unexpected goods.</p>
            <div className="hero-badges">
              <span>↗ Dispatch with care</span>
              <span>↺ Easy returns</span>
              <span>✦ Protected checkout</span>
            </div>
          </div>
        </section>
      )}

      {!q && !category && (
        <div className="home-intro">
          <div>
            <span className="eyebrow">The current edit</span>
            <h2>Objects with a point of view.</h2>
          </div>
          <p>Browse independent makers and everyday upgrades, gathered into easy-to-shop collections.</p>
        </div>
      )}

      {q && (
        <div className="search-results-header">
          <h2>Results for "{q}"</h2>
          <p>{products.length} product(s) found</p>
        </div>
      )}

      {category && (
        <div className="search-results-header">
          <h2>{categories.find(c => c.id === Number(category))?.name || 'Category'} Products</h2>
          <p>{products.length} product(s) found</p>
        </div>
      )}

      <div className="catalog-toolbar">
        <div className="catalog-count">
          {q || category ? `${products.length} pieces found` : 'Fresh from the marketplace'}
        </div>
        <div className="filters">
        <select value={sort} onChange={e => updateParams('sort', e.target.value)}>
          <option value="">Sort: Relevance</option>
          <option value="price_low">Price: Low to High</option>
          <option value="price_high">Price: High to Low</option>
          <option value="newest">Newest</option>
        </select>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {loading ? (
        <div className="loading">Loading products...</div>
      ) : (q || category) ? (
        products.length === 0 ? (
          <div className="empty-state">
            <p>No products found. Try a different search.</p>
            <button onClick={() => navigate('/')}>Browse All Products</button>
          </div>
        ) : (
          <div className="product-grid">
            {products.map(product => (
              <ProductCard key={product.id} product={product} />
            ))}
          </div>
        )
      ) : groupedByCategory.length > 0 ? (
        <div className="category-sections">
          {groupedByCategory.map(group => (
            <section key={group.id} className="category-section">
              <div className="section-header">
                <h3>{group.name}</h3>
                <Link to={`/?category=${group.id}`}>See all →</Link>
              </div>
              <div className="product-grid">
                {group.products.map(product => (
                  <ProductCard key={product.id} product={product} />
                ))}
              </div>
            </section>
          ))}
        </div>
      ) : (
        <div className="product-grid">
          {products.map(product => (
            <ProductCard key={product.id} product={product} />
          ))}
        </div>
      )}
    </div>
  )
}

function ProductCard({ product }) {
  const navigate = useNavigate()
  const { items, toggle } = useWishlist()
  const saved = items.some(item => item.id === product.id)
  return (
    <div className="product-card" onClick={() => navigate(`/products/${product.id}`)}>
      <div className="product-image">
        {product.images && product.images.length > 0 ? (
          <img src={product.images[0].image_url || product.images[0].image} alt={product.name} />
        ) : (
          <div className="no-image">📦</div>
        )}
        <button
          type="button"
          className={`wishlist-button ${saved ? 'saved' : ''}`}
          onClick={e => {
            e.stopPropagation()
            toggle(product)
          }}
          aria-label={saved ? `Remove ${product.name} from wishlist` : `Save ${product.name} to wishlist`}
        >
          {saved ? '♥' : '♡'}
        </button>
      </div>
      <div className="product-info">
        <div className="product-card-topline">
          <span>{product.category_name || 'Aabha edit'}</span>
          <span aria-hidden="true">↗</span>
        </div>
        <h3>{product.name}</h3>
        <p className="brand">{product.brand_name || ''}</p>
        {product.rating && (
          <p className="rating">
            <span className="stars">★ {product.rating}</span>
            <span className="rating-num">({product.rating} out of 5)</span>
          </p>
        )}
        <div className="price-row">
          <span className="price">{formatPrice(product.min_price)}</span>
        </div>
        {product.listings && product.listings.length > 0 && (
          <p className="vendor">{product.listings.length} seller(s)</p>
        )}
        <div className="product-card-footer">Explore piece <span aria-hidden="true">→</span></div>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Product Detail
// ---------------------------------------------------------------------------
function ProductDetailPage() {
  const { id } = useParams()
  const [product, setProduct] = useState(null)
  const [skus, setSkus] = useState([])
  const [selectedSku, setSelectedSku] = useState(null)
  const [quantity, setQuantity] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [added, setAdded] = useState(false)
  const { user } = useAuth()
  const navigate = useNavigate()

  useEffect(() => {
    setLoading(true)
    setAdded(false)
    Promise.all([
      publicFetch(`/products/${id}/`),
      publicFetch(`/skus/?product_id=${id}`),
    ])
      .then(([prodData, skuData]) => {
        setProduct(prodData)
        const skuList = skuData.results || skuData || []
        setSkus(skuList)
        if (skuList.length > 0) setSelectedSku(skuList[0].id)
      })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false))
  }, [id])

  const addToCart = async () => {
    if (!user) {
      navigate('/login')
      return
    }
    try {
      await apiFetch('/cart/', {
        method: 'POST',
        body: JSON.stringify({ sku_id: selectedSku, quantity }),
      })
      setAdded(true)
      setTimeout(() => setAdded(false), 3000)
    } catch (err) {
      setError(err.message)
    }
  }

  if (loading) return <div className="loading">Loading product...</div>
  if (error) return <div className="error-banner">{error}</div>
  if (!product) return <div className="empty-state">Product not found</div>

  const selected = skus.find(s => s.id === Number(selectedSku))
  const discount = selected && parseFloat(selected.mrp) > parseFloat(selected.selling_price)
    ? Math.round((1 - parseFloat(selected.selling_price) / parseFloat(selected.mrp)) * 100)
    : 0

  return (
    <div className="product-detail">
      <div className="breadcrumb">
        <Link to="/">Home</Link> › <Link to={`/?category=${product.category}`}>{product.category_name}</Link> › <span>{product.name}</span>
      </div>
      <div className="detail-grid">
        <div className="detail-images">
          {product.images && product.images.length > 0 ? (
            <img src={product.images[0].image_url || product.images[0].image} alt={product.name} />
          ) : (
            <div className="no-image large">📦</div>
          )}
          <span className="image-caption">Aabha marketplace / {product.category_name}</span>
        </div>
        <div className="detail-info">
          <span className="eyebrow">Selected for the edit</span>
          <h1>{product.name}</h1>
          <p className="detail-brand">{product.brand_name}</p>
          <p className="detail-category">{product.category_name}</p>
          {product.rating && (
            <p className="rating">
              <span className="stars">{'★'.repeat(Math.round(product.rating))}{'☆'.repeat(5 - Math.round(product.rating))}</span>
              <span className="rating-num">{product.rating} out of 5</span>
            </p>
          )}
          <p className="detail-desc">{product.description}</p>

          {skus.length > 0 && (
            <div className="sku-selector">
              <h3>Select Variant</h3>
              <select value={selectedSku} onChange={e => setSelectedSku(Number(e.target.value))}>
                {skus.map(sku => (
                  <option key={sku.id} value={sku.id}>
                    {sku.variant_label} - {formatPrice(sku.selling_price)} ({sku.available_stock} in stock)
                  </option>
                ))}
              </select>
            </div>
          )}

          {selected && (
            <div className="buy-box">
              <div className="price-row">
                <span className="current-price">{formatPrice(selected.selling_price)}</span>
                {discount > 0 && (
                  <>
                    <span className="mrp">{formatPrice(selected.mrp)}</span>
                    <span className="discount-badge">{discount}% off</span>
                  </>
                )}
              </div>
              <p className="tax-note">Taxes included · dispatched by a verified marketplace partner</p>
              <div className="qty-row">
                <label>Quantity:</label>
                <button onClick={() => setQuantity(Math.max(1, quantity - 1))}>−</button>
                <span>{quantity}</span>
                <button onClick={() => setQuantity(quantity + 1)}>+</button>
              </div>
              <div className="buy-buttons">
                <button className="add-to-cart" onClick={addToCart}>
                  {added ? '✓ Added to Cart' : 'Add to Cart'}
                </button>
                <button className="buy-now" onClick={addToCart}>Buy Now</button>
              </div>
              {added && <p className="added-note">✓ Item added to your cart. <Link to="/cart">View Cart</Link></p>}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Cart Page
// ---------------------------------------------------------------------------
function CartPage() {
  const [cart, setCart] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const { user } = useAuth()
  const navigate = useNavigate()

  useEffect(() => {
    if (!user) {
      navigate('/login')
      return
    }
    apiFetch('/cart/')
      .then(d => setCart(d))
      .catch(err => setError(err.message))
      .finally(() => setLoading(false))
  }, [user, navigate])

  const refreshCart = async () => {
    const data = await apiFetch('/cart/')
    setCart(data)
  }

  const updateQty = async (itemId, newQty) => {
    if (newQty < 1) return
    try {
      await apiFetch(`/cart/items/${itemId}/`, {
      method: 'PATCH',
      body: JSON.stringify({ quantity: newQty }),
      })
      await refreshCart()
    } catch (err) {
      setError(err.message)
    }
  }

  const removeItem = async (itemId) => {
    try {
      await apiFetch(`/cart/items/${itemId}/`, { method: 'DELETE' })
      await refreshCart()
    } catch (err) {
      setError(err.message)
    }
  }

  if (loading) return <div className="loading">Loading cart...</div>
  if (error) return <div className="error-banner">{error}</div>

  const items = cart?.items || []
  const total = items.reduce((sum, item) => sum + parseFloat(item.line_total || 0), 0)

  return (
    <div className="cart-page">
      <span className="eyebrow">Your selection</span>
      <h1>Your bag</h1>
      {items.length === 0 ? (
        <div className="empty-state">
          <p>Your cart is empty</p>
          <button onClick={() => navigate('/')}>Continue Shopping</button>
        </div>
      ) : (
        <div className="cart-layout">
          <div className="cart-items">
            {items.map(item => (
              <div key={item.id} className="cart-item">
                <div className="cart-item-info">
                  <h3>{item.product_name}</h3>
                  <p className="variant">{item.variant_label}</p>
                  <p className="sku">{item.sku_code}</p>
                  <p className="price">{formatPrice(item.price)}</p>
                </div>
                <div className="cart-item-actions">
                  <div className="qty-control">
                    <button onClick={() => updateQty(item.id, item.quantity - 1)}>−</button>
                    <span>{item.quantity}</span>
                    <button onClick={() => updateQty(item.id, item.quantity + 1)}>+</button>
                  </div>
                  <button className="remove-btn" onClick={() => removeItem(item.id)}>Remove</button>
                </div>
              </div>
            ))}
          </div>
          <div className="cart-summary">
            <h3>Order Summary</h3>
            <div className="summary-row">
              <span>Subtotal ({items.length} item{items.length > 1 ? 's' : ''})</span>
              <span>{formatPrice(total)}</span>
            </div>
            <div className="summary-row">
              <span>Shipping</span>
              <span>Calculated at checkout</span>
            </div>
            <div className="summary-row total">
              <span>Total</span>
              <span>{formatPrice(total)}</span>
            </div>
            <button className="checkout-btn" onClick={() => navigate('/checkout')}>Proceed to Checkout</button>
          </div>
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Checkout Page
// ---------------------------------------------------------------------------
function CheckoutPage() {
  const [addresses, setAddresses] = useState([])
  const [selectedAddressId, setSelectedAddressId] = useState('')
  const [address, setAddress] = useState('')
  const [city, setCity] = useState('')
  const [state, setState] = useState('')
  const [postalCode, setPostalCode] = useState('')
  const [phone, setPhone] = useState('')
  const [couponCode, setCouponCode] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [orderData, setOrderData] = useState(null)
  const { user } = useAuth()
  const navigate = useNavigate()

  useEffect(() => {
    if (!user) {
      navigate('/login')
      return
    }
    // Load saved addresses
    apiFetch('/me/addresses/')
      .then(d => {
        const list = d.results || d || []
        setAddresses(list)
        if (list.length > 0) {
          const def = list.find(a => a.is_default) || list[0]
          setSelectedAddressId(def.id)
          setAddress(def.line1)
          setCity(def.city)
          setState(def.state)
          setPostalCode(def.postal_code)
          setPhone(def.phone || user?.phone || '')
        }
      })
      .catch(err => setError(err.message))
  }, [user, navigate])

  const selectAddress = (addr) => {
    setSelectedAddressId(addr.id)
    setAddress(addr.line1)
    setCity(addr.city)
    setState(addr.state)
    setPostalCode(addr.postal_code)
    setPhone(addr.phone || user?.phone || '')
  }

  const placeOrder = async () => {
    if (!address || !city || !state || !postalCode) {
      setError('Please fill in all shipping fields')
      return
    }
    setLoading(true)
    setError('')
    try {
      const body = {
        shipping_address: {
          line1: address,
          city,
          state,
          postal_code: postalCode,
          country: 'India',
          phone: phone || user?.phone || '',
        },
      }
      if (couponCode) body.coupon_code = couponCode

      const data = await apiFetch('/checkout/', {
        method: 'POST',
        body: JSON.stringify(body),
      })
      setOrderData(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  if (orderData) {
    return (
      <div className="order-success">
        <h2>🎉 Order Placed!</h2>
        <p>Order Number: <strong>{orderData.order_number}</strong></p>
        <p>Total: <strong>{formatPrice(orderData.grand_total)}</strong></p>
        <p>Status: {orderData.status}</p>
        <button onClick={() => navigate('/orders')}>View My Orders</button>
        <button onClick={() => navigate('/')} className="secondary">Continue Shopping</button>
      </div>
    )
  }

  return (
    <div className="checkout-page">
      <h1>Checkout</h1>
      {error && <div className="error-banner">{error}</div>}
      <div className="checkout-form">
        {addresses.length > 0 && (
          <>
            <h3>Saved Addresses</h3>
            <div className="saved-addresses">
              {addresses.map(addr => (
                <div
                  key={addr.id}
                  className={`saved-address ${selectedAddressId === addr.id ? 'selected' : ''}`}
                  onClick={() => selectAddress(addr)}
                >
                  <p className="addr-label">{addr.label || 'Address'}{addr.is_default ? ' (Default)' : ''}</p>
                  <p>{addr.line1}{addr.line2 ? `, ${addr.line2}` : ''}</p>
                  <p>{addr.city}, {addr.state} - {addr.postal_code}</p>
                  <p>{addr.phone}</p>
                </div>
              ))}
            </div>
            <p className="or-divider">— or enter a new address —</p>
          </>
        )}

        <h3>Shipping Address</h3>
        <label>Address Line</label>
        <input value={address} onChange={e => setAddress(e.target.value)} placeholder="Street address" />

        <div className="form-row">
          <div>
            <label>City</label>
            <input value={city} onChange={e => setCity(e.target.value)} placeholder="City" />
          </div>
          <div>
            <label>State</label>
            <input value={state} onChange={e => setState(e.target.value)} placeholder="State" />
          </div>
        </div>

        <div className="form-row">
          <div>
            <label>Postal Code</label>
            <input value={postalCode} onChange={e => setPostalCode(e.target.value)} placeholder="PIN code" />
          </div>
          <div>
            <label>Phone</label>
            <input value={phone} onChange={e => setPhone(e.target.value)} placeholder="Phone number" />
          </div>
        </div>

        <h3>Coupon</h3>
        <input
          value={couponCode}
          onChange={e => setCouponCode(e.target.value)}
          placeholder="Enter coupon code (optional)"
        />

        <button className="place-order" onClick={placeOrder} disabled={loading}>
          {loading ? 'Placing Order...' : 'Place Order'}
        </button>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Orders Page
// ---------------------------------------------------------------------------
function OrdersPage() {
  const [orders, setOrders] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const { user } = useAuth()
  const navigate = useNavigate()

  useEffect(() => {
    if (!user) {
      navigate('/login')
      return
    }
    apiFetch('/orders/')
      .then(d => setOrders(Array.isArray(d?.results) ? d.results : Array.isArray(d) ? d : []))
      .catch(err => setError(err.message))
      .finally(() => setLoading(false))
  }, [user, navigate])

  if (loading) return <div className="loading">Loading orders...</div>
  if (error) return <div className="error-banner">{error}</div>

  return (
    <div className="orders-page">
      <h1>My Orders</h1>
      {orders.length === 0 ? (
        <div className="empty-state">
          <p>No orders yet</p>
          <button onClick={() => navigate('/')}>Start Shopping</button>
        </div>
      ) : (
        <div className="order-list">
          {orders.map(order => (
            <div key={order.id} className="order-card">
              <div className="order-header">
                <div className="order-header-left">
                  <span className="order-number">{order.order_number}</span>
                  <span className="order-date">Placed: {new Date(order.placed_at).toLocaleString('en-IN')}</span>
                </div>
                <span className={`order-status status-${order.status.toLowerCase()}`}>{order.status}</span>
              </div>
              <div className="order-body">
                <p>Total: <strong>{formatPrice(order.grand_total)}</strong></p>
                {order.vendororders && order.vendororders.map(vo => (
                  <div key={vo.id} className="vendor-order">
                    <p className="vendor-name">{vo.vendor_name}</p>
                    <p>Status: {vo.status}</p>
                    <p>Net Payable: {formatPrice(vo.net_payable)}</p>
                    {vo.items && vo.items.length > 0 && (
                      <div className="order-items">
                        {vo.items.map(item => (
                          <div key={item.id} className="order-item">
                            <span>{item.product_name_snapshot}</span>
                            <span>Qty: {item.quantity}</span>
                            <span>{formatPrice(item.line_total)}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Profile Page (NEW)
// ---------------------------------------------------------------------------
function ProfilePage() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const [firstName, setFirstName] = useState(user?.first_name || '')
  const [lastName, setLastName] = useState(user?.last_name || '')
  const [phone, setPhone] = useState(user?.phone || '')
  const [addresses, setAddresses] = useState([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  // Address form state
  const [addrLabel, setAddrLabel] = useState('Home')
  const [addrLine1, setAddrLine1] = useState('')
  const [addrLine2, setAddrLine2] = useState('')
  const [addrCity, setAddrCity] = useState('')
  const [addrState, setAddrState] = useState('')
  const [addrPostal, setAddrPostal] = useState('')
  const [addrPhone, setAddrPhone] = useState('')
  const [addrDefault, setAddrDefault] = useState(false)
  const [editingAddrId, setEditingAddrId] = useState(null)

  useEffect(() => {
    if (!user) {
      navigate('/login')
      return
    }
    loadAddresses()
  }, [user, navigate])

  const loadAddresses = async () => {
    try {
      const data = await apiFetch('/me/addresses/')
      setAddresses(data.results || data || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const saveProfile = async (e) => {
    e.preventDefault()
    setSaving(true)
    setMessage('')
    setError('')
    try {
      const data = await apiFetch('/me/', {
        method: 'PATCH',
        body: JSON.stringify({ first_name: firstName, last_name: lastName, phone }),
      })
      login({ ...user, ...data }, localStorage.getItem('aabastore_token'))
      setMessage('Profile updated successfully')
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  const saveAddress = async (e) => {
    e.preventDefault()
    setSaving(true)
    setMessage('')
    setError('')
    const payload = {
      label: addrLabel,
      line1: addrLine1,
      line2: addrLine2,
      city: addrCity,
      state: addrState,
      postal_code: addrPostal,
      phone: addrPhone || user?.phone || '',
      is_default: addrDefault,
    }
    try {
      if (editingAddrId) {
        await apiFetch(`/me/addresses/${editingAddrId}/`, {
          method: 'PATCH',
          body: JSON.stringify(payload),
        })
        setMessage('Address updated successfully')
      } else {
        await apiFetch('/me/addresses/', {
          method: 'POST',
          body: JSON.stringify(payload),
        })
        setMessage('Address added successfully')
      }
      // Reset form
      setAddrLabel('Home')
      setAddrLine1('')
      setAddrLine2('')
      setAddrCity('')
      setAddrState('')
      setAddrPostal('')
      setAddrPhone('')
      setAddrDefault(false)
      setEditingAddrId(null)
      await loadAddresses()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  const editAddress = (addr) => {
    setEditingAddrId(addr.id)
    setAddrLabel(addr.label || 'Home')
    setAddrLine1(addr.line1)
    setAddrLine2(addr.line2 || '')
    setAddrCity(addr.city)
    setAddrState(addr.state)
    setAddrPostal(addr.postal_code)
    setAddrPhone(addr.phone || '')
    setAddrDefault(addr.is_default)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const deleteAddress = async (addrId) => {
    if (!window.confirm('Are you sure you want to delete this address?')) return
    try {
      await apiFetch(`/me/addresses/${addrId}/`, { method: 'DELETE' })
      setMessage('Address deleted')
      await loadAddresses()
    } catch (err) {
      setError(err.message)
    }
  }

  const setDefaultAddress = async (addr) => {
    try {
      await apiFetch(`/me/addresses/${addr.id}/`, {
        method: 'PATCH',
        body: JSON.stringify({ is_default: true }),
      })
      await loadAddresses()
    } catch (err) {
      setError(err.message)
    }
  }

  if (loading) return <div className="loading">Loading profile...</div>

  return (
    <div className="profile-page">
      <h1>My Account</h1>
      {message && <div className="success-banner">{message}</div>}
      {error && <div className="error-banner">{error}</div>}

      <div className="profile-layout">
        <div className="profile-sidebar">
          <div className="profile-avatar">
            <span className="avatar-circle">{(user?.first_name || 'U')[0].toUpperCase()}</span>
            <div>
              <h3>{user?.full_name || user?.first_name || 'User'}</h3>
              <p>{user?.email}</p>
            </div>
          </div>
          <nav className="profile-nav">
            <a href="#profile-info" className="active">👤 Profile Information</a>
            <a href="#addresses">📍 My Addresses</a>
            <a href="#orders" onClick={(e) => { e.preventDefault(); navigate('/orders') }}>📦 My Orders</a>
          </nav>
        </div>

        <div className="profile-content">
          <section id="profile-info" className="profile-section">
            <h2>Profile Information</h2>
            <form onSubmit={saveProfile} className="profile-form">
              <div className="form-row">
                <div>
                  <label>First Name</label>
                  <input value={firstName} onChange={e => setFirstName(e.target.value)} required />
                </div>
                <div>
                  <label>Last Name</label>
                  <input value={lastName} onChange={e => setLastName(e.target.value)} />
                </div>
              </div>
              <label>Email</label>
              <input value={user?.email || ''} disabled className="disabled-input" />
              <label>Phone</label>
              <input value={phone} onChange={e => setPhone(e.target.value)} placeholder="+91 98765 43210" />
              <button type="submit" className="save-btn" disabled={saving}>
                {saving ? 'Saving...' : 'Save Changes'}
              </button>
            </form>
          </section>

          <section id="addresses" className="profile-section">
            <h2>My Addresses</h2>
            {addresses.length > 0 ? (
              <div className="address-list">
                {addresses.map(addr => (
                  <div key={addr.id} className="address-card">
                    <div className="address-card-header">
                      <span className="addr-label">{addr.label || 'Address'}</span>
                      {addr.is_default && <span className="default-badge">Default</span>}
                    </div>
                    <p>{addr.line1}{addr.line2 ? `, ${addr.line2}` : ''}</p>
                    <p>{addr.city}, {addr.state} - {addr.postal_code}</p>
                    <p>{addr.country}</p>
                    <p>Phone: {addr.phone}</p>
                    <div className="address-actions">
                      <button onClick={() => editAddress(addr)}>✏️ Edit</button>
                      {!addr.is_default && (
                        <button onClick={() => setDefaultAddress(addr)}>Set Default</button>
                      )}
                      <button onClick={() => deleteAddress(addr.id)} className="danger">🗑️ Delete</button>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="no-addresses">No addresses saved yet.</p>
            )}

            <h3 className="add-address-title">{editingAddrId ? 'Edit Address' : 'Add New Address'}</h3>
            <form onSubmit={saveAddress} className="profile-form">
              <label>Address Label</label>
              <select value={addrLabel} onChange={e => setAddrLabel(e.target.value)}>
                <option value="Home">Home</option>
                <option value="Work">Work</option>
                <option value="Other">Other</option>
              </select>
              <label>Address Line 1</label>
              <input value={addrLine1} onChange={e => setAddrLine1(e.target.value)} placeholder="House no, street" required />
              <label>Address Line 2 (optional)</label>
              <input value={addrLine2} onChange={e => setAddrLine2(e.target.value)} placeholder="Area, landmark" />
              <div className="form-row">
                <div>
                  <label>City</label>
                  <input value={addrCity} onChange={e => setAddrCity(e.target.value)} required />
                </div>
                <div>
                  <label>State</label>
                  <input value={addrState} onChange={e => setAddrState(e.target.value)} required />
                </div>
              </div>
              <div className="form-row">
                <div>
                  <label>Postal Code</label>
                  <input value={addrPostal} onChange={e => setAddrPostal(e.target.value)} required />
                </div>
                <div>
                  <label>Phone</label>
                  <input value={addrPhone} onChange={e => setAddrPhone(e.target.value)} placeholder="+91 98765 43210" />
                </div>
              </div>
              <label className="checkbox-label">
                <input type="checkbox" checked={addrDefault} onChange={e => setAddrDefault(e.target.checked)} />
                Set as default address
              </label>
              <div className="form-actions">
                <button type="submit" className="save-btn" disabled={saving}>
                  {saving ? 'Saving...' : (editingAddrId ? 'Update Address' : 'Add Address')}
                </button>
                {editingAddrId && (
                  <button type="button" className="cancel-btn" onClick={() => {
                    setEditingAddrId(null)
                    setAddrLabel('Home')
                    setAddrLine1('')
                    setAddrLine2('')
                    setAddrCity('')
                    setAddrState('')
                    setAddrPostal('')
                    setAddrPhone('')
                    setAddrDefault(false)
                  }}>
                    Cancel
                  </button>
                )}
              </div>
            </form>
          </section>
        </div>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Login / Register Pages
// ---------------------------------------------------------------------------
function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { login } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()

  useEffect(() => {
    if (searchParams.get('reason') === 'session-expired') {
      setError('Your session expired. Please sign in again.')
    }
  }, [searchParams])

  const handleLogin = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      const resp = await fetch(`${API_URL}/auth/login/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      })
      const data = await parseResponse(resp)
      if (!resp.ok) {
        throw new Error(data?.detail || 'Login failed')
      }
      login(data.user, data.access_token, data.refresh_token)
      navigate('/')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h1 className="auth-logo">AabhaStore</h1>
        <h2>Login</h2>
        {error && <div className="error-banner">{error}</div>}
        <form onSubmit={handleLogin}>
          <label>Email</label>
          <input
            type="email"
            value={email}
            onChange={e => setEmail(e.target.value)}
            placeholder="you@example.com"
            required
          />
          <label>Password</label>
          <input
            type="password"
            value={password}
            onChange={e => setPassword(e.target.value)}
            placeholder="••••••••"
            required
          />
          <button type="submit" disabled={loading}>
            {loading ? 'Logging in...' : 'Login'}
          </button>
        </form>
        <p className="auth-link">
          Don't have an account? <a onClick={() => navigate('/register')}>Sign up</a>
        </p>
      </div>
    </div>
  )
}

function RegisterPage() {
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { login } = useAuth()
  const navigate = useNavigate()

  const handleRegister = async (e) => {
    e.preventDefault()
    setError('')
    if (password !== confirmPassword) {
      setError('Passwords do not match')
      return
    }
    if (password.length < 8) {
      setError('Password must be at least 8 characters')
      return
    }
    setLoading(true)
    try {
      const resp = await fetch(`${API_URL}/auth/register/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password, first_name: firstName, last_name: lastName, phone }),
      })
      const data = await parseResponse(resp)
      if (!resp.ok) {
        throw new Error(data?.detail || 'Registration failed')
      }
      login(data.user, data.access_token, data.refresh_token)
      navigate('/')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h1 className="auth-logo">AabhaStore</h1>
        <h2>Create Account</h2>
        {error && <div className="error-banner">{error}</div>}
        <form onSubmit={handleRegister}>
          <div className="form-row">
            <div>
              <label>First Name</label>
              <input
                type="text"
                value={firstName}
                onChange={e => setFirstName(e.target.value)}
                placeholder="First name"
                required
              />
            </div>
            <div>
              <label>Last Name</label>
              <input
                type="text"
                value={lastName}
                onChange={e => setLastName(e.target.value)}
                placeholder="Last name"
              />
            </div>
          </div>
          <label>Email</label>
          <input
            type="email"
            value={email}
            onChange={e => setEmail(e.target.value)}
            placeholder="you@example.com"
            required
          />
          <label>Phone (optional)</label>
          <input
            type="tel"
            value={phone}
            onChange={e => setPhone(e.target.value)}
            placeholder="+91 98765 43210"
          />
          <label>Password</label>
          <input
            type="password"
            value={password}
            onChange={e => setPassword(e.target.value)}
            placeholder="At least 8 characters"
            required
          />
          <label>Confirm Password</label>
          <input
            type="password"
            value={confirmPassword}
            onChange={e => setConfirmPassword(e.target.value)}
            placeholder="Re-enter password"
            required
          />
          <button type="submit" disabled={loading}>
            {loading ? 'Creating account...' : 'Sign Up'}
          </button>
        </form>
        <p className="auth-link">
          Already have an account? <a onClick={() => navigate('/login')}>Login</a>
        </p>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Main App
// ---------------------------------------------------------------------------
function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Layout><HomePage /></Layout>} />
      <Route path="/products/:id" element={<Layout><ProductDetailPage /></Layout>} />
      <Route path="/cart" element={<Layout><CartPage /></Layout>} />
      <Route path="/checkout" element={<Layout><CheckoutPage /></Layout>} />
      <Route path="/orders" element={<Layout><OrdersPage /></Layout>} />
      <Route path="/profile" element={<Layout><ProfilePage /></Layout>} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="*" element={<Navigate to="/" />} />
    </Routes>
  )
}

function App() {
  return (
    <AuthProvider>
      <WishlistProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </WishlistProvider>
    </AuthProvider>
  )
}

export default App