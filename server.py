# Save this file as server.py
import socket
import threading

# --- Configuration ---
HOST = '127.0.0.1'  # Localhost
PORT = 65432        
clients = []        # List of connected client sockets
names = []          # List of client usernames
clients_lock = threading.Lock() # Lock for thread-safe list operations

def broadcast(message, _connection):
    """Sends a message to all clients except the sender."""
    with clients_lock:
        for client in clients:
            if client != _connection:
                try:
                    client.send(message)
                except:
                   
                    remove_client(client)

def remove_client(connection):
    """Safely removes a client from the lists."""
    if connection in clients:
        idx = clients.index(connection)
        name = names[idx]
        
      
        with clients_lock:
            clients.remove(connection)
            names.remove(name)
        
        connection.close()
        print(f"[SERVER] {name} has disconnected.")
        broadcast(f"[SYSTEM] {name} has left the chat.".encode('utf-8'), connection)

def handle_client(connection, address):
    """Handles a single client connection."""
    print(f"[NEW CONNECTION] {address} connected.")

    try:
       
        name = connection.recv(1024).decode('utf-8')
        with clients_lock:
            names.append(name)
            clients.append(connection)
        
        print(f"[USERNAME] {address} is now {name}")
        broadcast(f"[SYSTEM] {name} has joined the chat!".encode('utf-8'), connection)
        connection.send("Welcome to the chat! Type 'exit' to quit.".encode('utf-8'))

      
        while True:
           
            message_data = connection.recv(1024) 
            
            if not message_data:
                
                remove_client(connection)
                break

            full_message = f"<{name}> {message_data.decode('utf-8')}".encode('utf-8')
            print(f"[CHAT] <{name}> sent a message.")
            broadcast(full_message, connection)

    except Exception as e:
        print(f"[ERROR] {e}")
        remove_client(connection)

def start_server():
    """Main function to start the server."""
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.bind((HOST, PORT))
    server_socket.listen()
    print(f"[LISTENING] Server is listening on {HOST}:{PORT}")

    while True:
        connection, address = server_socket.accept()
        thread = threading.Thread(target=handle_client, args=(connection, address), daemon=True)
        thread.start()

if __name__ == "__main__":
    start_server()