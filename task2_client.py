
import socket
import threading
import sys
import os

def receive_messages(client_socket):
    """Continuously receive messages from the server."""
    file_buffers = {} # Key: filename, Value: {'size': int, 'data': b''}

    while True:
        try:
            data = client_socket.recv(4096)
            if not data:
                print("Disconnected from server. Press ENTER to exit.")
                client_socket.close()
                break
            
            try:
                message = data.decode('utf-8')

                if message.startswith('FILE_IN|'):
                   
                    _, sender, filename, filesize = message.split('|')
                    print(f"\n[FILE] Incoming file from {sender}: {filename} ({filesize} bytes).")
                    print("Receiving...")
                
                    file_buffers[filename] = {'size': int(filesize), 'received': 0, 'data': b''}

                elif message.startswith('FILE_END|'):
                    filename = message.split('|', 1)[1]
                    if filename in file_buffers:
                        save_path = f"received_{filename}"
                        with open(save_path, 'wb') as f:
                            f.write(file_buffers[filename]['data'])
                        print(f"\n[FILE] Successfully received and saved: {save_path}")
                        del file_buffers[filename]
                    else:
                        print(f"\n[WARN] Received FILE_END for unknown file: {filename}")
                
                elif message.startswith('FILE_GO|'):
                    print(f"[SYSTEM] Server approved file transfer: {message.split('|',1)[1]}. Sending...")

                elif message.startswith('Welcome!') or message.startswith('[SYSTEM]') or message.startswith('<'):
                
                    print(message)
                
                else:
                    print(message)

            except UnicodeDecodeError:
               
                active_filename = None
                for filename, info in file_buffers.items():
                    if info['received'] < info['size']:
                        active_filename = filename
                        break
                
                if active_filename:
                    file_buffers[active_filename]['data'] += data
                    file_buffers[active_filename]['received'] += len(data)
                    
                 
                    info = file_buffers[active_filename]
                    progress = (info['received'] / info['size']) * 100
                    print(f"\rDownloading {active_filename}: {progress:.2f}% complete", end="")
                    if info['received'] == info['size']:
                        print()

                else:
                    print(f"[WARN] Received {len(data)} bytes of unexpected binary data.")
                
        except Exception as e:
            print(f"An error occurred in receiver: {e}")
            client_socket.close()
            break

def start_client():
    HOST = '127.0.0.1' 
    PORT = 65432       

    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    
    try:
        client_socket.connect((HOST, PORT))
    except ConnectionRefusedError:
        print("Could not connect to the server. Is it running?")
        sys.exit()

    username = input("Enter your username: ")
    client_socket.send(username.encode('utf-8'))

    receiver_thread = threading.Thread(target=receive_messages, args=(client_socket,), daemon=True)
    receiver_thread.start()

    print(f"Connected as {username}. Type a message, 'exit', or '/send <user> <filepath>'")
    
    try:
        while True:
            message = input()
            
            if message.lower() == 'exit':
                break
            
            elif message.startswith('/send'):
                
                try:
                    parts = message.split(' ', 2)
                    target_name = parts[1]
                    filepath = parts[2]

                    if not os.path.exists(filepath):
                        print(f"[ERROR] File not found: {filepath}")
                        continue
                    
                    filesize = os.path.getsize(filepath)
                    filename = os.path.basename(filepath)
                    
                    client_socket.send(f"FILE|{target_name}|{filename}|{filesize}".encode('utf-8'))
                    
                    with open(filepath, 'rb') as f:
                        while True:
                            chunk = f.read(4096)
                            if not chunk:
                                break 
                            client_socket.send(chunk)
                    
                    print(f"[FILE] Finished sending {filename}.")
                    
                except (IndexError, FileNotFoundError):
                    print("[ERROR] Invalid command. Use: /send <username> <filepath>")
                except Exception as e:
                    print(f"Error sending file: {e}")
            
            else:
                client_socket.send(f"CHAT|{message}".encode('utf-8'))
            
    except (EOFError, KeyboardInterrupt):
        print("\nDisconnecting...")
    finally:
        client_socket.close()
        print("Connection closed.")

if __name__ == "__main__":
    start_client()