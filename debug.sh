#!/bin/bash

echo "=== Local Debug Script ==="
echo ""

# Check if already running
if lsof -ti:3000 >/dev/null 2>&1; then
    echo "Server already running on port 3000"
else
    echo "Installing dependencies..."
    npm install --silent

    echo "Creating .env file..."
    if [ ! -f .env ]; then
        cat > .env << 'EOF'
JWT_SECRET=local-dev-secret-key-32-chars-min-required
NODE_ENV=development
PORT=3000
CORS_ORIGIN=http://localhost:3000
EOF
    fi

    echo "Starting server..."
    node server.js &
    SERVER_PID=$!
    echo "Server PID: $SERVER_PID"
    sleep 2
fi

echo ""
echo "=== Testing APIs ==="
echo ""

# Health check
echo "1. Health Check"
curl -s http://localhost:3000/api/health | jq . 2>/dev/null || curl -s http://localhost:3000/api/health
echo ""

# Register test user
echo ""
echo "2. Register Test User"
curl -s -X POST http://localhost:3000/api/register \
  -H "Content-Type: application/json" \
  -d '{"username":"testuser","email":"test@example.com","password":"Test123456"}' | jq . 2>/dev/null || curl -s http://localhost:3000/api/register
echo ""

# Duplicate registration (should fail)
echo ""
echo "3. Duplicate Registration (should fail)"
curl -s -X POST http://localhost:3000/api/register \
  -H "Content-Type: application/json" \
  -d '{"username":"testuser","email":"test@example.com","password":"Test123456"}' | jq . 2>/dev/null
echo ""

# Login
echo ""
echo "4. Login"
TOKEN=$(curl -s -X POST http://localhost:3000/api/login \
  -H "Content-Type: application/json" \
  -d '{"username":"testuser","password":"Test123456"}' | jq -r '.token' 2>/dev/null)

if [ "$TOKEN" != "null" ] && [ -n "$TOKEN" ]; then
    echo "Token received: ${TOKEN:0:20}..."
    echo ""

    echo "5. Get Current User"
    curl -s http://localhost:3000/api/me \
      -H "Authorization: Bearer $TOKEN" | jq . 2>/dev/null
    echo ""

    echo "6. Update Profile"
    curl -s -X PUT http://localhost:3000/api/profile \
      -H "Content-Type: application/json" \
      -H "Authorization: Bearer $TOKEN" \
      -d '{"bio":"Hello from local test!"}' | jq . 2>/dev/null
    echo ""
else
    echo "Login failed or no token received"
fi

echo ""
echo "7. Test Rate Limit (5 fast requests)"
for i in {1..5}; do
    RESPONSE=$(curl -s -w "%{http_code}" -X POST http://localhost:3000/api/login \
      -H "Content-Type: application/json" \
      -d '{"username":"wrong","password":"wrong"}' \
      -o /dev/null)
    echo "Request $i: HTTP $RESPONSE"
done

echo ""
echo "=== Tests Complete ==="
echo ""
echo "View logs: cat users.json"
echo "Stop server: kill $SERVER_PID" 2>/dev/null || echo "Server running in background"
echo "Open: http://localhost:3000"
