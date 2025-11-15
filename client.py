# Save this file as client.py
import socket
import threading
import sys

def receive_messages(client_socket):
    """Continuously receive messages from the server."""
    while True:
        try:
            message = client_socket.recv(1024).decode('utf-8')
            if not message:
                # Server disconnected
                print("Disconnected from server. Press ENTER to exit.")
                client_socket.close()
                break
            
            # This is where we will handle file logic in Phase 2
            print(message) # Print the incoming message
                
        except:
            print("An error occurred. Disconnecting.")
            client_socket.close()
            break

def start_client():
    HOST = '127.0.0.1'  # The server's IP
    PORT = 65432        # The server's port

    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    
    try:
        client_socket.connect((HOST, PORT))
    except ConnectionRefusedError:
        print("Could not connect to the server. Is it running?")
        sys.exit()

    # 1. Send username
    username = input("Enter your username: ")
    client_socket.send(username.encode('utf-8'))

    # 2. Start the receiver thread
    receiver_thread = threading.Thread(target=receive_messages, args=(client_socket,), daemon=True)
    receiver_thread.start()

    # 3. Main thread for sending messages
    print(f"Connected as {username}. You can start typing.")
    
    try:
        while True:
            message = input() # Wait for user input
            
            if message.lower() == 'exit':
                print("Disconnecting...")
                break
            
            # In Phase 2, we will check for commands like /send
            # For now, just send the raw message
            client_socket.send(message.encode('utf-8'))
            
    except (EOFError, KeyboardInterrupt):
        print("\nDisconnecting...")
    finally:
        client_socket.close()
        print("Connection closed.")

if __name__ == "__main__":
    start_client()