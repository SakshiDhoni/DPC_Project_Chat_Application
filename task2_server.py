# Save this as server.py (replaces the old one)
import socket
import threading

# --- Configuration ---
HOST = '127.0.0.2'  
PORT = 65431       
clients = []        
names = []          
clients_lock = threading.Lock() 

# --- broadcast and remove_client functions ---
def broadcast(message_data, _connection):
    """Sends a message to all clients except the sender."""
    with clients_lock:
        for client in clients:
            if client != _connection:
                try:
                    # ADDED b'\n' for message framing
                    client.send(message_data + b'\n')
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
        # ADDED b'\n'
        broadcast(f"[SYSTEM] {name} has left the chat.".encode('utf-8'), connection)

# --- THIS IS THE UPGRADED FUNCTION ---
def handle_client(connection, address):
    print(f"[NEW CONNECTION] {address} connected.")
    name = "" # Initialize name
    
    try:
        # 1. Receive the username
        # We can't use .recv(1024) anymore, must read line by line
        # But the *first* message (username) doesn't have a newline.
        # So we'll keep this one part as-is.
        name = connection.recv(1024).decode('utf-8')
        if not name:
            raise Exception("Client did not send a name.")
            
        with clients_lock:
            names.append(name)
            clients.append(connection)
        
        print(f"[USERNAME] {address} is now {name}")
        # ADDED b'\n'
        broadcast(f"[SYSTEM] {name} has joined the chat!".encode('utf-8'), connection)
        
        # Use .format() for older Python versions
        welcome_message = "Welcome to the chat, {}! Say hi or use the 'Attach File' button.".format(name)
        # ADDED b'\n'
        connection.send(welcome_message.encode('utf-8') + b'\n')

        # 2. Main loop to receive messages
        buffer = b""
        while True:
            # Read data and add to buffer
            data = connection.recv(4096) 
            if not data:
                break # Client disconnected
            
            buffer += data
            
            # Process as many newline-terminated messages as we have
            while b'\n' in buffer:
                # Split at the first newline
                message_data, buffer = buffer.split(b'\n', 1)
                message = message_data.decode('utf-8')
                
                parts = message.split('|', 3) 
                msg_type = parts[0]

                if msg_type == 'CHAT':
                    # It's a chat message
                    full_message = f"<{name}> {parts[1]}".encode('utf-8')
                    print(f"[CHAT] <{name}> sent a message.")
                    # Broadcast function adds the newline
                    broadcast(full_message, connection)

                elif msg_type == 'FILE':
                    # It's a file transfer request
                    target_name = parts[1]
                    filename = parts[2]
                    filesize = int(parts[3])
                    print(f"[FILE] {name} wants to send {filename} ({filesize} bytes) to {target_name}")

                    # Find the target client's connection (CASE-INSENSITIVE)
                    target_conn = None
                    target_name_lower = target_name.lower()
                    
                    with clients_lock:
                        name_list_lower = [n.lower() for n in names]
                        if target_name_lower in name_list_lower:
                            idx = name_list_lower.index(target_name_lower)
                            target_conn = clients[idx]
                    
                    if target_conn:
                        # 1. Notify the receiver (ADD \n)
                        target_conn.send(f"FILE_IN|{name}|{filename}|{filesize}".encode('utf-8') + b'\n')
                        
                        # 2. Tell the sender to start sending (ADD \n)
                        connection.send(f"FILE_GO|{filename}".encode('utf-8') + b'\n')

                        # 3. Server acts as a proxy:
                        bytes_to_receive = filesize
                        
                        # We must clear the buffer of any text commands
                        # and use *only* raw .recv() calls for the binary data
                        
                        # Read binary data
                        while bytes_to_receive > 0:
                            # Use a standard recv, not the buffer
                            chunk = connection.recv(min(bytes_to_receive, 4096)) 
                            if not chunk:
                                break
                            
                            target_conn.send(chunk) # Forward raw binary
                            bytes_to_receive -= len(chunk)
                        
                        print(f"[FILE] Transfer of {filename} complete.")
                        # 4. Notify receiver that it's done (ADD \n)
                        target_conn.send(f"FILE_END|{filename}".encode('utf-8') + b'\n')
                    else:
                        # Target user not found (ADD \n)
                        connection.send(f"[SYSTEM] User '{target_name}' not found or is offline.".encode('utf-8') + b'\n')
            
            # end of while b'\n' in buffer
        # end of while True (recv)
    except Exception as e:
        print(f"[ERROR] An error occurred with {name}: {e}")
    finally:
        # This 'finally' block ensures cleanup even if an error occurs
        if connection in clients:
            remove_client(connection)

# --- start_server() function ---
def start_server():
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((HOST, PORT))
    server_socket.listen()
    print(f"[LISTENING] Server is listening on {HOST}:{PORT}")
    
    try:
        while True:
            connection, address = server_socket.accept()
            thread = threading.Thread(target=handle_client, args=(connection, address), daemon=True)
            thread.start()
            
    except KeyboardInterrupt:
        print("\n[STOPPING] Server is shutting down...")
        with clients_lock:
            for client in clients:
                try:
                    # ADDED b'\n'
                    client.send("[SYSTEM] Server is shutting down.".encode('utf-8') + b'\n')
                    client.close()
                except:
                    pass 
        server_socket.close()
        print("[STOPPED] Server has stopped.")

if __name__ == "__main__":
    start_server()