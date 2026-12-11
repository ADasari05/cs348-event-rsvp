import React, { useState, useEffect, useCallback, useRef } from 'react';

const inputStyle = {
  width: '100%',
  maxWidth: '420px',
  padding: '6px 8px',
  border: '1px solid #ccc',
  borderRadius: '3px',
  display: 'block',
};

const labelStyle = {
  display: 'block',
  fontWeight: 'bold',
  marginBottom: '4px',
  fontSize: '14px',
};

const boxStyle = {
  padding: '12px 14px',
  border: '1px solid #d1d5db',
  borderRadius: '4px',
  marginBottom: '20px',
  background: '#ffffff',
};

export default function App() {
  const [path, setPath] = useState(window.location.pathname);
  const [health, setHealth] = useState(null);
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem('cs348_user');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });

  // Auth form state
  const [authMode, setAuthMode] = useState('login'); // 'login' | 'register'
  const [authUsername, setAuthUsername] = useState('');
  const [authPassword, setAuthPassword] = useState('');
  const [showAuthModalOnEvent, setShowAuthModalOnEvent] = useState(false);

  // Dynamic Categories & RSVP Statuses from DB (Stage 2 Deliverable 2c)
  const [categories, setCategories] = useState([]);
  const [newCategoryName, setNewCategoryName] = useState('');
  const [rsvpStatuses, setRsvpStatuses] = useState([]);

  // Creator Dashboard state
  const [myEvents, setMyEvents] = useState([]);
  const [dashboardCategoryFilter, setDashboardCategoryFilter] = useState('');
  const [title, setTitle] = useState('');
  const [hostName, setHostName] = useState('');
  const [categoryId, setCategoryId] = useState('');
  const [eventDate, setEventDate] = useState('');
  const [location, setLocation] = useState('');
  const [description, setDescription] = useState('');
  const [maxCapacity, setMaxCapacity] = useState('');
  const [imageFile, setImageFile] = useState(null);
  const [creatingEvent, setCreatingEvent] = useState(false);

  // Single Event Page state (/event/<uuid>)
  const [currentEvent, setCurrentEvent] = useState(null);
  const [loadingEvent, setLoadingEvent] = useState(false);
  const [isEditingEvent, setIsEditingEvent] = useState(false);
  const [editTitle, setEditTitle] = useState('');
  const [editHostName, setEditHostName] = useState('');
  const [editCategoryId, setEditCategoryId] = useState('');
  const [editEventDate, setEditEventDate] = useState('');
  const [editLocation, setEditLocation] = useState('');
  const [editDescription, setEditDescription] = useState('');
  const [editMaxCapacity, setEditMaxCapacity] = useState('');
  const [editImageFile, setEditImageFile] = useState(null);
  const [editRemoveImage, setEditRemoveImage] = useState(false);

  // RSVP submission state
  const [attendeeName, setAttendeeName] = useState('');
  const [rsvpStatus, setRsvpStatus] = useState('Going');
  const [partySize, setPartySize] = useState(1);
  const [submittingRsvp, setSubmittingRsvp] = useState(false);

  // RSVP Filter & Report state (Stage 2 Deliverable 2b)
  const [filterStatus, setFilterStatus] = useState('All');
  const [filterMinGuests, setFilterMinGuests] = useState('');
  const [filterMaxGuests, setFilterMaxGuests] = useState('');
  const [filterSearch, setFilterSearch] = useState('');
  const [reportData, setReportData] = useState(null);
  const appliedFiltersRef = useRef({ status: 'All', minGuests: '', maxGuests: '', search: '' });
  const lastLoadedEventIdRef = useRef(null);

  // Feedback banners
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState('');

  const showNotice = (msg) => {
    setNotice(msg);
    setTimeout(() => setNotice(''), 4000);
  };

  const userId = user?.id ?? null;

  const navigateTo = (newPath) => {
    window.history.pushState({}, '', newPath);
    setPath(newPath);
    setError(null);
    setIsEditingEvent(false);
  };

  useEffect(() => {
    const onPopState = () => setPath(window.location.pathname);
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const eventIdFromPath = path.startsWith('/event/')
    ? path.replace('/event/', '').split('/')[0].trim()
    : null;

  // Fetch health, current user, and dynamic categories once on mount
  useEffect(() => {
    const init = async () => {
      try {
        const [healthRes, catRes, statusRes, meRes] = await Promise.all([
          fetch('/api/health'),
          fetch('/api/categories'),
          fetch('/api/rsvp-statuses'),
          fetch('/api/auth/me'),
        ]);

        const healthData = await healthRes.json().catch(() => null);
        setHealth(healthData);

        const catData = await catRes.json().catch(() => null);
        if (catData?.success) {
          setCategories(catData.data);
          if (catData.data.length > 0) {
            setCategoryId((prev) => prev || String(catData.data[0].id));
          }
        }

        const statusData = await statusRes.json().catch(() => null);
        if (statusData?.success) {
          setRsvpStatuses(statusData.data);
          if (statusData.data.length > 0) {
            setRsvpStatus(statusData.data[0].label);
          }
        }

        const meData = await meRes.json().catch(() => null);
        if (meData?.success && meData.user) {
          setUser((prev) => (prev?.id === meData.user.id ? prev : meData.user));
          localStorage.setItem('cs348_user', JSON.stringify(meData.user));
        } else if (meData?.success && !meData.user) {
          setUser(null);
          localStorage.removeItem('cs348_user');
        }
      } catch {
        setHealth({ status: 'offline', database: { connected: false } });
      }
    };
    init();
  }, []);

  // Fetch user's created events on dashboard
  const fetchMyEvents = useCallback(async () => {
    if (!userId) {
      setMyEvents([]);
      return;
    }
    try {
      const query = dashboardCategoryFilter
        ? `?category_id=${encodeURIComponent(dashboardCategoryFilter)}`
        : '';
      const res = await fetch(`/api/events/mine${query}`);
      const data = await res.json();
      if (data.success) {
        setMyEvents(data.data);
      }
    } catch {
      // ignore
    }
  }, [userId, dashboardCategoryFilter]);

  useEffect(() => {
    if (!eventIdFromPath && userId) {
      fetchMyEvents();
    }
  }, [eventIdFromPath, userId, fetchMyEvents]);

  // Fetch single event and filtered report when on /event/<uuid>
  const fetchEventReport = useCallback(
    async (evId, statusVal = 'All', minG = '', maxG = '', searchVal = '') => {
      if (!evId) return;
      appliedFiltersRef.current = {
        status: statusVal,
        minGuests: minG,
        maxGuests: maxG,
        search: searchVal,
      };
      const params = new URLSearchParams();
      if (statusVal && statusVal !== 'All') params.set('status', statusVal);
      if (minG !== '') params.set('min_guests', minG);
      if (maxG !== '') params.set('max_guests', maxG);
      if (searchVal.trim() !== '') params.set('search', searchVal.trim());

      const res = await fetch(`/api/events/${evId}/report?${params.toString()}`);
      const data = await res.json();
      if (data.success) {
        setReportData(data);
      }
    },
    []
  );

  const fetchEventDetails = useCallback(
    async (evId, silent = false) => {
      if (!evId) return;
      if (!silent) setLoadingEvent(true);
      setError(null);
      try {
        const res = await fetch(`/api/events/${evId}`);
        const data = await res.json();
        if (data.success) {
          setCurrentEvent(data.data);
          const { status, minGuests, maxGuests, search } = appliedFiltersRef.current;
          await fetchEventReport(evId, status, minGuests, maxGuests, search);
        } else {
          setCurrentEvent(null);
          setError(data.error || 'Event not found.');
        }
      } catch {
        setError('Could not load event details.');
      } finally {
        if (!silent) setLoadingEvent(false);
      }
    },
    [fetchEventReport]
  );

  useEffect(() => {
    if (eventIdFromPath) {
      const isSameEvent = lastLoadedEventIdRef.current === eventIdFromPath;
      if (!isSameEvent) {
        lastLoadedEventIdRef.current = eventIdFromPath;
        appliedFiltersRef.current = { status: 'All', minGuests: '', maxGuests: '', search: '' };
        setFilterStatus('All');
        setFilterMinGuests('');
        setFilterMaxGuests('');
        setFilterSearch('');
      }
      fetchEventDetails(eventIdFromPath, isSameEvent);
    } else {
      lastLoadedEventIdRef.current = null;
    }
  }, [eventIdFromPath, userId, fetchEventDetails]);

  // Auth handlers
  const handleAuthSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    const endpoint = authMode === 'login' ? '/api/auth/login' : '/api/auth/register';
    try {
      const res = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: authUsername.trim(),
          password: authPassword,
        }),
      });
      const data = await res.json();
      if (data.success) {
        setUser(data.user);
        localStorage.setItem('cs348_user', JSON.stringify(data.user));
        setHostName(data.user.username);
        setAuthUsername('');
        setAuthPassword('');
        setShowAuthModalOnEvent(false);
        showNotice(`Logged in as ${data.user.username}.`);
      } else {
        setError(data.error || 'Authentication failed.');
      }
    } catch {
      setError('Failed to connect to authentication server.');
    }
  };

  const handleLogout = async () => {
    await fetch('/api/auth/logout', { method: 'POST' }).catch(() => {});
    setUser(null);
    localStorage.removeItem('cs348_user');
    setIsEditingEvent(false);
    navigateTo('/');
    showNotice('Logged out.');
  };

  // Add dynamic category to DB
  const handleAddCategory = async (e) => {
    e.preventDefault();
    if (!newCategoryName.trim()) return;
    try {
      const res = await fetch('/api/categories', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: newCategoryName.trim() }),
      });
      const data = await res.json();
      if (data.success) {
        const catRes = await fetch('/api/categories');
        const catData = await catRes.json();
        if (catData.success) {
          setCategories(catData.data);
        }
        setCategoryId(String(data.data.id));
        setNewCategoryName('');
        showNotice(`Category "${data.data.name}" saved to database.`);
      }
    } catch {
      setError('Could not add category.');
    }
  };

  // Create Event handler
  const handleCreateEvent = async (e) => {
    e.preventDefault();
    if (!title.trim() || !eventDate.trim() || !location.trim()) return;
    setCreatingEvent(true);
    setError(null);

    try {
      const formData = new FormData();
      formData.append('title', title.trim());
      formData.append('host_name', (hostName || user?.username || '').trim());
      formData.append('category_id', categoryId);
      formData.append('event_date', eventDate.trim());
      formData.append('location', location.trim());
      formData.append('description', description.trim());
      formData.append('max_capacity', maxCapacity.trim());
      if (imageFile) {
        formData.append('image', imageFile);
      }

      const res = await fetch('/api/events', {
        method: 'POST',
        body: formData,
      });
      const data = await res.json();
      if (data.success) {
        setTitle('');
        setEventDate('');
        setLocation('');
        setDescription('');
        setMaxCapacity('');
        setImageFile(null);
        showNotice('Event created! Redirecting to your shareable event link...');
        navigateTo(`/event/${data.data.id}`);
      } else {
        setError(data.error || 'Failed to create event.');
      }
    } catch {
      setError('Error creating event.');
    } finally {
      setCreatingEvent(false);
    }
  };

  // Start editing event (creator only)
  const startEditingEvent = () => {
    if (!currentEvent) return;
    setEditTitle(currentEvent.title);
    setEditHostName(currentEvent.host_name);
    setEditCategoryId(currentEvent.category_id ? String(currentEvent.category_id) : '');
    setEditEventDate(currentEvent.event_date);
    setEditLocation(currentEvent.location);
    setEditDescription(currentEvent.description || '');
    setEditMaxCapacity(currentEvent.max_capacity != null ? String(currentEvent.max_capacity) : '');
    setEditImageFile(null);
    setEditRemoveImage(false);
    setIsEditingEvent(true);
  };

  // Save updated event (creator only)
  const handleUpdateEvent = async (e) => {
    e.preventDefault();
    if (!currentEvent) return;
    setError(null);

    try {
      const formData = new FormData();
      formData.append('title', editTitle.trim());
      formData.append('host_name', editHostName.trim());
      formData.append('category_id', editCategoryId);
      formData.append('event_date', editEventDate.trim());
      formData.append('location', editLocation.trim());
      formData.append('description', editDescription.trim());
      formData.append('max_capacity', editMaxCapacity.trim());
      if (editRemoveImage) {
        formData.append('remove_image', 'true');
      }
      if (editImageFile) {
        formData.append('image', editImageFile);
      }

      const res = await fetch(`/api/events/${currentEvent.id}`, {
        method: 'PUT',
        body: formData,
      });
      const data = await res.json();
      if (data.success) {
        setCurrentEvent(data.data);
        setIsEditingEvent(false);
        showNotice('Event details updated in PostgreSQL.');
      } else {
        setError(data.error || 'Failed to update event.');
      }
    } catch {
      setError('Error updating event.');
    }
  };

  // Delete event (creator only)
  const handleDeleteEvent = async (evId) => {
    setError(null);
    try {
      const res = await fetch(`/api/events/${evId}`, {
        method: 'DELETE',
      });
      const data = await res.json();
      if (data.success) {
        showNotice('Event deleted.');
        if (eventIdFromPath === evId) {
          navigateTo('/');
        } else {
          fetchMyEvents();
        }
      } else {
        setError(data.error || 'Failed to delete event.');
      }
    } catch {
      setError('Error deleting event.');
    }
  };

  // Submit RSVP
  const handleCreateRsvp = async (e) => {
    e.preventDefault();
    if (!attendeeName.trim() || !currentEvent) return;
    setSubmittingRsvp(true);
    setError(null);

    try {
      const res = await fetch(`/api/events/${currentEvent.id}/rsvps`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          attendee_name: attendeeName.trim(),
          status: rsvpStatus,
          party_size: Number(partySize) || 1,
        }),
      });
      const data = await res.json();
      if (data.success) {
        setAttendeeName('');
        setRsvpStatus('Going');
        setPartySize(1);
        showNotice('Your RSVP has been recorded!');
        await fetchEventDetails(currentEvent.id, true);
      } else {
        setError(data.error || 'Failed to submit RSVP.');
      }
    } catch {
      setError('Error submitting RSVP.');
    } finally {
      setSubmittingRsvp(false);
    }
  };

  // Delete an RSVP row (event creator only)
  const handleDeleteRsvp = async (rsvpId) => {
    setError(null);
    try {
      const res = await fetch(`/api/rsvps/${rsvpId}`, {
        method: 'DELETE',
      });
      const data = await res.json();
      if (data.success) {
        showNotice('RSVP deleted.');
        await fetchEventDetails(currentEvent.id, true);
      } else {
        setError(data.error || 'Failed to delete RSVP.');
      }
    } catch {
      setError('Error deleting RSVP.');
    }
  };

  const copyShareLink = (evId) => {
    const url = `${window.location.origin}/event/${evId}`;
    navigator.clipboard.writeText(url).then(
      () => showNotice(`Shareable link copied: ${url}`),
      () => showNotice(`Link: ${url}`)
    );
  };

  return (
    <div>
      {/* System Status & Top Bar */}
      <header style={{ marginBottom: '20px' }}>
        <div
          style={{
            padding: '8px 12px',
            background: '#f3f4f6',
            border: '1px solid #d1d5db',
            borderRadius: '4px',
            fontSize: '14px',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '8px',
          }}
        >
          <div>
            <strong>System Status:</strong> Backend: {health?.status === 'online' ? 'Online' : 'Offline'} | Database:{' '}
            {health?.database?.connected
              ? `${health.database.dialect?.toUpperCase()} Connected`
              : 'Disconnected'}
          </div>
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
            {eventIdFromPath && (
              <button onClick={() => navigateTo('/')}>Home / My Events</button>
            )}
            {user ? (
              <>
                <span>
                  Creator Account: <strong>{user.username}</strong>
                </span>
                <button onClick={handleLogout}>Log Out</button>
              </>
            ) : (
              eventIdFromPath && (
                <button onClick={() => setShowAuthModalOnEvent(!showAuthModalOnEvent)}>
                  {showAuthModalOnEvent ? 'Hide Creator Login' : 'Creator Login'}
                </button>
              )
            )}
          </div>
        </div>
      </header>

      {error && (
        <div
          style={{
            padding: '10px',
            background: '#fee2e2',
            border: '1px solid #ef4444',
            color: '#991b1b',
            marginBottom: '16px',
            borderRadius: '4px',
          }}
        >
          <strong>Error:</strong> {error}
        </div>
      )}

      {notice && (
        <div
          style={{
            padding: '10px',
            background: '#dcfce7',
            border: '1px solid #22c55e',
            color: '#166534',
            marginBottom: '16px',
            borderRadius: '4px',
          }}
        >
          {notice}
        </div>
      )}

      {/* Optional inline login when viewing an event link while logged out */}
      {!user && eventIdFromPath && showAuthModalOnEvent && (
        <div style={boxStyle}>
          <h3 style={{ marginTop: 0, fontSize: '16px' }}>
            {authMode === 'login' ? 'Creator Login' : 'Register Creator Account'}
          </h3>
          <form onSubmit={handleAuthSubmit}>
            <div style={{ marginBottom: '8px' }}>
              <label style={labelStyle}>Username:</label>
              <input
                type="text"
                value={authUsername}
                onChange={(e) => setAuthUsername(e.target.value)}
                required
                style={inputStyle}
              />
            </div>
            <div style={{ marginBottom: '10px' }}>
              <label style={labelStyle}>Password:</label>
              <input
                type="password"
                value={authPassword}
                onChange={(e) => setAuthPassword(e.target.value)}
                required
                style={inputStyle}
              />
            </div>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button type="submit">
                {authMode === 'login' ? 'Log In' : 'Register'}
              </button>
              <button
                type="button"
                onClick={() => setAuthMode(authMode === 'login' ? 'register' : 'login')}
              >
                {authMode === 'login' ? 'Need an account? Register' : 'Have an account? Log In'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* ====================================================================
          VIEW 1: UNLISTED SHAREABLE EVENT & RSVP PAGE (/event/<uuid>)
         ==================================================================== */}
      {eventIdFromPath ? (
        loadingEvent ? (
          <p>Loading event...</p>
        ) : !currentEvent ? (
          <div style={boxStyle}>
            <h2 style={{ marginTop: 0 }}>Event Not Found</h2>
            <p>This event link may be invalid or the event was deleted by its creator.</p>
            <button onClick={() => navigateTo('/')}>Go to Home Page</button>
          </div>
        ) : (
          <div>
            {/* Shareable Link Banner */}
            <div
              style={{
                ...boxStyle,
                background: '#f9fafb',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: '8px',
              }}
            >
              <div style={{ fontSize: '14px' }}>
                <strong>Shareable Event Link:</strong>{' '}
                <code>{`${window.location.origin}/event/${currentEvent.id}`}</code>
              </div>
              <button onClick={() => copyShareLink(currentEvent.id)}>Copy Link</button>
            </div>

            {/* Event Details or Creator Edit Form */}
            <section style={boxStyle}>
              {!isEditingEvent ? (
                <div>
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'flex-start',
                      flexWrap: 'wrap',
                      gap: '8px',
                    }}
                  >
                    <h1 style={{ margin: '0 0 8px 0', fontSize: '24px' }}>
                      {currentEvent.title}
                    </h1>
                    {currentEvent.is_creator && (
                      <div style={{ display: 'flex', gap: '8px' }}>
                        <button onClick={startEditingEvent}>Edit Event</button>
                        <button onClick={() => handleDeleteEvent(currentEvent.id)}>
                          Delete Event
                        </button>
                      </div>
                    )}
                  </div>

                  <p style={{ margin: '4px 0', fontSize: '14px' }}>
                    <strong>Category:</strong> {currentEvent.category_name} |{' '}
                    <strong>Host:</strong> {currentEvent.host_name}
                  </p>
                  <p style={{ margin: '4px 0', fontSize: '14px' }}>
                    <strong>Date & Time:</strong>{' '}
                    {currentEvent.event_date
                      ? new Date(currentEvent.event_date).toLocaleString()
                      : currentEvent.event_date}{' '}
                    | <strong>Location:</strong> {currentEvent.location} |{' '}
                    <strong>Capacity:</strong>{' '}
                    {currentEvent.max_capacity != null
                      ? `${currentEvent.going_headcount ?? 0} / ${currentEvent.max_capacity} Going guests`
                      : 'Unlimited'}
                  </p>

                  {currentEvent.description && (
                    <div
                      style={{
                        marginTop: '12px',
                        padding: '10px',
                        background: '#f9fafb',
                        border: '1px solid #e5e7eb',
                        borderRadius: '4px',
                        whiteSpace: 'pre-wrap',
                      }}
                    >
                      {currentEvent.description}
                    </div>
                  )}

                  {currentEvent.image_url && (
                    <div style={{ marginTop: '14px' }}>
                      <img
                        src={currentEvent.image_url}
                        alt={currentEvent.title}
                        style={{
                          maxWidth: '100%',
                          maxHeight: '320px',
                          border: '1px solid #d1d5db',
                          borderRadius: '4px',
                        }}
                      />
                    </div>
                  )}
                </div>
              ) : (
                <form onSubmit={handleUpdateEvent}>
                  <h2 style={{ marginTop: 0, fontSize: '18px' }}>
                    Edit Event Details (Creator Only)
                  </h2>
                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>Event Title: *</label>
                    <input
                      type="text"
                      value={editTitle}
                      onChange={(e) => setEditTitle(e.target.value)}
                      required
                      style={inputStyle}
                    />
                  </div>
                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>Host Name: *</label>
                    <input
                      type="text"
                      value={editHostName}
                      onChange={(e) => setEditHostName(e.target.value)}
                      required
                      style={inputStyle}
                    />
                  </div>
                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>
                      Category (Dynamically Loaded from Database):
                    </label>
                    <select
                      value={editCategoryId}
                      onChange={(e) => setEditCategoryId(e.target.value)}
                      style={inputStyle}
                    >
                      <option value="">-- Select Category --</option>
                      {categories.map((cat) => (
                        <option key={cat.id} value={cat.id}>
                          {cat.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>Date & Time: *</label>
                    <input
                      type="datetime-local"
                      value={editEventDate}
                      onChange={(e) => setEditEventDate(e.target.value)}
                      required
                      style={inputStyle}
                    />
                  </div>
                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>Location: *</label>
                    <input
                      type="text"
                      value={editLocation}
                      onChange={(e) => setEditLocation(e.target.value)}
                      required
                      style={inputStyle}
                    />
                  </div>
                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>Description:</label>
                    <textarea
                      rows={3}
                      value={editDescription}
                      onChange={(e) => setEditDescription(e.target.value)}
                      style={inputStyle}
                    />
                  </div>
                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>Max Capacity (Going Guests, Optional):</label>
                    <input
                      type="number"
                      min="1"
                      value={editMaxCapacity}
                      onChange={(e) => setEditMaxCapacity(e.target.value)}
                      placeholder="Leave blank for unlimited"
                      style={{ ...inputStyle, maxWidth: '220px' }}
                    />
                  </div>
                  <div style={{ marginBottom: '12px' }}>
                    <label style={labelStyle}>Replace Picture (Optional):</label>
                    <input
                      type="file"
                      accept="image/*"
                      onChange={(e) => setEditImageFile(e.target.files?.[0] || null)}
                    />
                    {currentEvent.image_url && (
                      <div style={{ marginTop: '6px' }}>
                        <label style={{ fontSize: '13px' }}>
                          <input
                            type="checkbox"
                            checked={editRemoveImage}
                            onChange={(e) => setEditRemoveImage(e.target.checked)}
                          />{' '}
                          Remove existing picture
                        </label>
                      </div>
                    )}
                  </div>
                  <div style={{ display: 'flex', gap: '8px' }}>
                    <button type="submit">Save Changes</button>
                    <button type="button" onClick={() => setIsEditingEvent(false)}>
                      Cancel
                    </button>
                  </div>
                </form>
              )}
            </section>

            {/* Who Is Going & Filtered Report Section (Stage 2 Deliverable 2b) */}
            <section style={boxStyle}>
              <h2 style={{ marginTop: 0, fontSize: '18px', borderBottom: '1px solid #e5e7eb', paddingBottom: '6px' }}>
                Who Is Going — Attendee List & Filtered Report
              </h2>

              {/* Filter Controls */}
              <div
                style={{
                  display: 'flex',
                  flexWrap: 'wrap',
                  gap: '10px',
                  alignItems: 'flex-end',
                  background: '#f9fafb',
                  padding: '10px',
                  border: '1px solid #e5e7eb',
                  borderRadius: '4px',
                  marginBottom: '12px',
                }}
              >
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 'bold' }}>
                    RSVP Status:
                  </label>
                  <select
                    value={filterStatus}
                    onChange={(e) => {
                      setFilterStatus(e.target.value);
                      fetchEventReport(currentEvent.id, e.target.value, filterMinGuests, filterMaxGuests, filterSearch);
                    }}
                    style={{ padding: '4px 6px', border: '1px solid #ccc', borderRadius: '3px' }}
                  >
                    <option value="All">All Statuses</option>
                    {rsvpStatuses.map((s) => (
                      <option key={s.id} value={s.label}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 'bold' }}>
                    Min Party Size:
                  </label>
                  <input
                    type="number"
                    min="1"
                    value={filterMinGuests}
                    onChange={(e) => setFilterMinGuests(e.target.value)}
                    placeholder="e.g. 1"
                    style={{ width: '90px', padding: '4px 6px', border: '1px solid #ccc', borderRadius: '3px' }}
                  />
                </div>

                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 'bold' }}>
                    Max Party Size:
                  </label>
                  <input
                    type="number"
                    min="1"
                    value={filterMaxGuests}
                    onChange={(e) => setFilterMaxGuests(e.target.value)}
                    placeholder="e.g. 10"
                    style={{ width: '90px', padding: '4px 6px', border: '1px solid #ccc', borderRadius: '3px' }}
                  />
                </div>

                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 'bold' }}>
                    Search Name:
                  </label>
                  <input
                    type="text"
                    value={filterSearch}
                    onChange={(e) => setFilterSearch(e.target.value)}
                    placeholder="Attendee name"
                    style={{ width: '140px', padding: '4px 6px', border: '1px solid #ccc', borderRadius: '3px' }}
                  />
                </div>

                <div style={{ display: 'flex', gap: '6px' }}>
                  <button
                    type="button"
                    onClick={() =>
                      fetchEventReport(currentEvent.id, filterStatus, filterMinGuests, filterMaxGuests, filterSearch)
                    }
                  >
                    Filter Report
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setFilterStatus('All');
                      setFilterMinGuests('');
                      setFilterMaxGuests('');
                      setFilterSearch('');
                      fetchEventReport(currentEvent.id, 'All', '', '', '');
                    }}
                  >
                    Reset
                  </button>
                </div>
              </div>

              {/* Generated Summary Report Statistics */}
              {reportData?.summary && (
                <div
                  style={{
                    padding: '8px 12px',
                    background: '#f3f4f6',
                    border: '1px solid #d1d5db',
                    borderRadius: '4px',
                    fontSize: '13px',
                    marginBottom: '12px',
                  }}
                >
                  <strong>Report Summary:</strong> Matching RSVPs:{' '}
                  <strong>{reportData.summary.total_rsvps}</strong> (Total Headcount:{' '}
                  <strong>{reportData.summary.total_headcount}</strong>) | Going:{' '}
                  <strong>
                    {reportData.summary.going_rsvps} ({reportData.summary.going_headcount} guests)
                  </strong>{' '}
                  | Maybe:{' '}
                  <strong>
                    {reportData.summary.maybe_rsvps} ({reportData.summary.maybe_headcount} guests)
                  </strong>{' '}
                  | Not Going: <strong>{reportData.summary.not_going_rsvps}</strong> | Going Rate:{' '}
                  <strong>{reportData.summary.attendance_rate_percent}%</strong>
                </div>
              )}

              {/* Attendee List Table */}
              {!reportData?.data || reportData.data.length === 0 ? (
                <p style={{ fontSize: '14px' }}>No RSVPs match the current criteria yet.</p>
              ) : (
                <table
                  style={{
                    width: '100%',
                    borderCollapse: 'collapse',
                    fontSize: '14px',
                  }}
                >
                  <thead>
                    <tr style={{ background: '#f9fafb', borderBottom: '2px solid #d1d5db', textAlign: 'left' }}>
                      <th style={{ padding: '8px', border: '1px solid #e5e7eb' }}>Name</th>
                      <th style={{ padding: '8px', border: '1px solid #e5e7eb' }}>RSVP Status</th>
                      <th style={{ padding: '8px', border: '1px solid #e5e7eb' }}>Party Size</th>
                      <th style={{ padding: '8px', border: '1px solid #e5e7eb' }}>Submitted</th>
                      {currentEvent.is_creator && (
                        <th style={{ padding: '8px', border: '1px solid #e5e7eb' }}></th>
                      )}
                    </tr>
                  </thead>
                  <tbody>
                    {reportData.data.map((rsvp) => (
                      <tr key={rsvp.id} style={{ borderBottom: '1px solid #e5e7eb' }}>
                        <td style={{ padding: '8px', border: '1px solid #e5e7eb' }}>
                          {rsvp.attendee_name}
                        </td>
                        <td style={{ padding: '8px', border: '1px solid #e5e7eb' }}>
                          {rsvp.status}
                        </td>
                        <td style={{ padding: '8px', border: '1px solid #e5e7eb' }}>
                          {rsvp.party_size}
                        </td>
                        <td style={{ padding: '8px', border: '1px solid #e5e7eb', color: '#6b7280' }}>
                          {rsvp.created_at ? new Date(rsvp.created_at).toLocaleString() : '-'}
                        </td>
                        {currentEvent.is_creator && (
                          <td style={{ padding: '8px', border: '1px solid #e5e7eb' }}>
                            <button
                              onClick={() => handleDeleteRsvp(rsvp.id)}
                              style={{ fontSize: '12px', padding: '2px 8px' }}
                            >
                              Delete
                            </button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>

            {/* Submit RSVP Section Below Attendee List */}
            <section style={boxStyle}>
              <h2 style={{ marginTop: 0, fontSize: '18px', borderBottom: '1px solid #e5e7eb', paddingBottom: '6px' }}>
                Submit Your RSVP
              </h2>
              <form onSubmit={handleCreateRsvp}>
                <div style={{ marginBottom: '10px' }}>
                  <label style={labelStyle}>Your Name: *</label>
                  <input
                    type="text"
                    value={attendeeName}
                    onChange={(e) => setAttendeeName(e.target.value)}
                    placeholder="Enter your name"
                    required
                    style={inputStyle}
                  />
                </div>

                <div style={{ marginBottom: '10px' }}>
                  <label style={labelStyle}>RSVP Status: *</label>
                  <select
                    value={rsvpStatus}
                    onChange={(e) => setRsvpStatus(e.target.value)}
                    style={inputStyle}
                  >
                    {rsvpStatuses.map((s) => (
                      <option key={s.id} value={s.label}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div style={{ marginBottom: '12px' }}>
                  <label style={labelStyle}>Party Size (Number of Guests Including You):</label>
                  <input
                    type="number"
                    min="1"
                    max="50"
                    value={partySize}
                    onChange={(e) => setPartySize(e.target.value)}
                    style={{ ...inputStyle, maxWidth: '120px' }}
                  />
                </div>

                <button type="submit" disabled={submittingRsvp || !attendeeName.trim()}>
                  {submittingRsvp ? 'Submitting...' : 'Submit RSVP'}
                </button>
              </form>
            </section>
          </div>
        )
      ) : (
        /* ====================================================================
           VIEW 2: HOME / CREATOR DASHBOARD (/)
           ==================================================================== */
        <div>
          {!user ? (
            <section style={boxStyle}>
              <h2 style={{ marginTop: 0, fontSize: '20px' }}>
                {authMode === 'login' ? 'Creator Log In' : 'Register Creator Account'}
              </h2>
              <p style={{ fontSize: '14px', color: '#4b5563' }}>
                Log in or register to create an event and generate a shareable RSVP link. Only the creator of an event can modify its details.
              </p>
              <form onSubmit={handleAuthSubmit}>
                <div style={{ marginBottom: '10px' }}>
                  <label style={labelStyle}>Username: *</label>
                  <input
                    type="text"
                    value={authUsername}
                    onChange={(e) => setAuthUsername(e.target.value)}
                    required
                    style={inputStyle}
                  />
                </div>
                <div style={{ marginBottom: '12px' }}>
                  <label style={labelStyle}>Password: *</label>
                  <input
                    type="password"
                    value={authPassword}
                    onChange={(e) => setAuthPassword(e.target.value)}
                    required
                    style={inputStyle}
                  />
                </div>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <button type="submit">
                    {authMode === 'login' ? 'Log In' : 'Create Account'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setAuthMode(authMode === 'login' ? 'register' : 'login')}
                  >
                    {authMode === 'login'
                      ? 'Need an account? Register'
                      : 'Already have an account? Log In'}
                  </button>
                </div>
              </form>
            </section>
          ) : (
            <>
              {/* Create New Event Form */}
              <section style={boxStyle}>
                <h2 style={{ marginTop: 0, fontSize: '20px', borderBottom: '1px solid #e5e7eb', paddingBottom: '6px' }}>
                  Create New Event
                </h2>
                <form onSubmit={handleCreateEvent}>
                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>Event Title: *</label>
                    <input
                      type="text"
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      placeholder="e.g. CS 34800 Project Study Night"
                      required
                      style={inputStyle}
                    />
                  </div>

                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>Host Name: *</label>
                    <input
                      type="text"
                      value={hostName || user.username}
                      onChange={(e) => setHostName(e.target.value)}
                      required
                      style={inputStyle}
                    />
                  </div>

                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>
                      Category (Dynamically Populated from PostgreSQL):
                    </label>
                    <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
                      <select
                        value={categoryId}
                        onChange={(e) => setCategoryId(e.target.value)}
                        style={{ ...inputStyle, maxWidth: '240px' }}
                      >
                        {categories.map((cat) => (
                          <option key={cat.id} value={cat.id}>
                            {cat.name}
                          </option>
                        ))}
                      </select>
                      <input
                        type="text"
                        value={newCategoryName}
                        onChange={(e) => setNewCategoryName(e.target.value)}
                        placeholder="New category name"
                        style={{ padding: '5px 8px', border: '1px solid #ccc', borderRadius: '3px', width: '160px' }}
                      />
                      <button type="button" onClick={handleAddCategory}>
                        + Add Category to DB
                      </button>
                    </div>
                  </div>

                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>Date & Time: *</label>
                    <input
                      type="datetime-local"
                      value={eventDate}
                      onChange={(e) => setEventDate(e.target.value)}
                      required
                      style={inputStyle}
                    />
                  </div>

                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>Location: *</label>
                    <input
                      type="text"
                      value={location}
                      onChange={(e) => setLocation(e.target.value)}
                      placeholder="e.g. WALC 1055"
                      required
                      style={inputStyle}
                    />
                  </div>

                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>Event Description:</label>
                    <textarea
                      rows={3}
                      value={description}
                      onChange={(e) => setDescription(e.target.value)}
                      placeholder="Describe the event..."
                      style={inputStyle}
                    />
                  </div>

                  <div style={{ marginBottom: '10px' }}>
                    <label style={labelStyle}>Max Capacity (Going Guests, Optional):</label>
                    <input
                      type="number"
                      min="1"
                      value={maxCapacity}
                      onChange={(e) => setMaxCapacity(e.target.value)}
                      placeholder="Leave blank for unlimited"
                      style={{ ...inputStyle, maxWidth: '220px' }}
                    />
                  </div>

                  <div style={{ marginBottom: '14px' }}>
                    <label style={labelStyle}>Event Picture (Optional):</label>
                    <input
                      type="file"
                      accept="image/*"
                      onChange={(e) => setImageFile(e.target.files?.[0] || null)}
                    />
                  </div>

                  <button type="submit" disabled={creatingEvent}>
                    {creatingEvent ? 'Creating Event...' : 'Create Event & Generate Shareable Link'}
                  </button>
                </form>
              </section>

              {/* My Created Events Section */}
              <section style={boxStyle}>
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    borderBottom: '1px solid #e5e7eb',
                    paddingBottom: '6px',
                    marginBottom: '12px',
                    flexWrap: 'wrap',
                    gap: '8px',
                  }}
                >
                  <h2 style={{ margin: 0, fontSize: '20px' }}>My Created Events</h2>
                  <div>
                    <label style={{ fontSize: '13px', fontWeight: 'bold', marginRight: '6px' }}>
                      Filter by Category:
                    </label>
                    <select
                      value={dashboardCategoryFilter}
                      onChange={(e) => setDashboardCategoryFilter(e.target.value)}
                      style={{ padding: '4px 6px', border: '1px solid #ccc', borderRadius: '3px' }}
                    >
                      <option value="">All Categories</option>
                      {categories.map((cat) => (
                        <option key={cat.id} value={cat.id}>
                          {cat.name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {myEvents.length === 0 ? (
                  <p style={{ fontSize: '14px' }}>
                    You have not created any events yet. Use the form above to generate an event link.
                  </p>
                ) : (
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '14px' }}>
                    <thead>
                      <tr style={{ background: '#f9fafb', borderBottom: '2px solid #d1d5db', textAlign: 'left' }}>
                        <th style={{ padding: '8px', border: '1px solid #e5e7eb' }}>Title</th>
                        <th style={{ padding: '8px', border: '1px solid #e5e7eb' }}>Category</th>
                        <th style={{ padding: '8px', border: '1px solid #e5e7eb' }}>Date & Time</th>
                        <th style={{ padding: '8px', border: '1px solid #e5e7eb' }}>Location</th>
                        <th style={{ padding: '8px', border: '1px solid #e5e7eb' }}>RSVPs</th>
                        <th style={{ padding: '8px', border: '1px solid #e5e7eb' }}></th>
                      </tr>
                    </thead>
                    <tbody>
                      {myEvents.map((ev) => (
                        <tr key={ev.id} style={{ borderBottom: '1px solid #e5e7eb' }}>
                          <td style={{ padding: '8px', border: '1px solid #e5e7eb' }}>
                            <strong>{ev.title}</strong>
                          </td>
                          <td style={{ padding: '8px', border: '1px solid #e5e7eb' }}>
                            {ev.category_name}
                          </td>
                          <td style={{ padding: '8px', border: '1px solid #e5e7eb' }}>
                            {ev.event_date ? new Date(ev.event_date).toLocaleString() : '-'}
                          </td>
                          <td style={{ padding: '8px', border: '1px solid #e5e7eb' }}>
                            {ev.location}
                          </td>
                          <td style={{ padding: '8px', border: '1px solid #e5e7eb' }}>
                            {ev.rsvp_count}
                          </td>
                          <td style={{ padding: '8px', border: '1px solid #e5e7eb' }}>
                            <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                              <button
                                onClick={() => navigateTo(`/event/${ev.id}`)}
                                style={{ fontSize: '12px', padding: '2px 8px' }}
                              >
                                Open Event
                              </button>
                              <button
                                onClick={() => copyShareLink(ev.id)}
                                style={{ fontSize: '12px', padding: '2px 8px' }}
                              >
                                Copy Link
                              </button>
                              <button
                                onClick={() => handleDeleteEvent(ev.id)}
                                style={{ fontSize: '12px', padding: '2px 8px' }}
                              >
                                Delete
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </section>
            </>
          )}
        </div>
      )}
    </div>
  );
}
