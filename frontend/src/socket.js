import { io } from 'socket.io-client'
import { API_URL, getToken } from './api'

let socket = null

// One socket per logged-in session. The JWT is verified by the server on handshake.
export function connectSocket() {
  if (socket) return socket
  socket = io(API_URL, { auth: (cb) => cb({ token: getToken() }), transports: ['websocket', 'polling'] })
  return socket
}

export function disconnectSocket() {
  if (socket) { socket.disconnect(); socket = null }
}
