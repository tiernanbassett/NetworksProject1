import socket #Required for setting up the proxy server and handle requests
import threading #Required to handle multiple requests at a time
import tkinter as tk #Using pythons GUI for the admin console
from tkinter import scrolledtext #Required for the console logs
import time #Required to calculate response time

MAX_DATA_SIZE = 4096 #Server will handle a max of 4KB per transfer
PORT = 8080  #Port the proxy server will listen to
SERVER = socket.gethostbyname(socket.gethostname()) #Fetches the IP address of the machine
ADDR = (SERVER, PORT) #Combiens the two into a tuple
FORMAT = 'ISO-8859-1' #I'll need this to decode requests
OK = """HTTP/1.1 200 Connection established\r\nProxy-agent: Proxy\r\n\r\n""".encode() #Message that tells the client a connection is established


class ProxyServer:
    def __init__(self, host='127.0.0.1', port=8080): #Constructor
        self.server_address = (host, port) #IP and port combined
        self.cache = {} #Dictionary for cache
        self.blocked_urls = []  #List for blocked URLs

        self.root = tk.Tk() #Setting up the GUI
        self.root.title("Proxy Server Management Console") #Title on top of the box

        self.text_area = scrolledtext.ScrolledText(self.root, wrap=tk.WORD, width=80, height=20, state=tk.DISABLED) #Set up read-only logs area
        self.text_area.pack(padx=10, pady=10)  #Just some padding around the text

        self.block_entry = tk.Entry(self.root, width=40) #Creates an area for users to type urls to block
        self.block_entry.pack(pady=5) #Just some padding
        self.block_button = tk.Button(self.root, text="Block URL", command=self.block_url) #Creates a button that when pressed goes to block_url
        self.block_button.pack(pady=5) #Just some padding

        self.unblock_entry = tk.Entry(self.root, width=40) #Creates an area for users to type urls to unblock
        self.unblock_entry.pack(pady=5) #Some padding
        self.unblock_button = tk.Button(self.root, text="Unblock URL", command=self.unblock_url) #Creates a button that when pressed goes to unblovk_url
        self.unblock_button.pack(pady=5)

        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM) #Creates a socket using IPv4 and TCP/IP
        self.server_socket.bind(self.server_address) #Binds the socket with the IP and port address 
        self.server_socket.listen(10) #Makes the socket listen, allowing a backlog of 10 connections to be queued at a time

        threading.Thread(target=self.run_server, daemon=True).start() #Starts a new thread to run the server in  the background

    def log(self, message):
        self.text_area.config(state=tk.NORMAL)  # Enable editing
        self.text_area.insert(tk.END, f"{message}\n")  # Insert the message
        self.text_area.config(state=tk.DISABLED)  # Disable editing again
        self.text_area.see(tk.END)  # Scroll to the end

    def run_server(self): #Continuously accepts and handles requests
        while True: #Goes on forever
            conn, addr = self.server_socket.accept() #Accepts a connection and returns the socket and the address of the client
            threading.Thread(target=self.handle_client, args=(conn, addr)).start() #Starts a thread to handle the client

    def block_url(self): #Used to block urls
        url = self.block_entry.get() #Gets whatever is in the text area
        if url not in self.blocked_urls:  #Checks if the url is in the list
            self.blocked_urls.append(url) #If it isn't then we add it
            self.log(f"Blocked URL: {url}") #Sends log to console
        self.block_entry.delete(0, tk.END) #Clears the text area where the url was typed

    def unblock_url(self): #Unblock a url
        url = self.unblock_entry.get() #Gets the url from the input area
        if url in self.blocked_urls:  #Checks if its blocked
            self.blocked_urls.remove(url) #Removes it from the list if it is
            self.log(f"Unblocked URL: {url}") #Logs the action
        self.unblock_entry.delete(0, tk.END) #Clears the input area

    def handle_client(self, conn, addr): #Handles communication with a single client
        try:
            request = conn.recv(MAX_DATA_SIZE) #Attempts to receieve a max of 4KB from the client
            if not request: #Checks if a request was made
                conn.close() #If there wasnt close the socket
                return #Return to running the server

            message = request.decode(FORMAT) #Decode the bytes received using the ISO format specified earlier

            try: 
                method, url, webserver, port = self.parse_message(message) #Returns the request method, the url requested, the web servee we're tryingto connect to and the port of the webserver 
            except ValueError as e:
                self.log(f"Error parsing request: {e}") #Logs if there's an error
                self.log(f"Raw request: {message}") #Shows the request message
                conn.close() #Closes the socket
                return #Return to running the server

            if any(blocked_url in url for blocked_url in self.blocked_urls):  #Checks if the url is in the blocked urls list
                self.log(f"Blocked request to {url}") #Logs if it was blocked
                conn.close() #Closes the socket
                return  #Returns to running server

            self.log(f"Request from {addr}: {method} {url}") #Logs the request from client, specifying the IP and socket that requested it

            try:
                server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM) #Creates a new socket for the proxy to connect to the web server
                server_socket.connect((webserver, port)) #Connects to the web server
            except socket.error as e:
                self.log(f"Error connecting to {webserver}:{port}: {e}") #Lets us know an error has occured
                conn.close() #Closes the client socket
                return #Return to running the server
                
            if method == "GET": #Checks if the method extracted is GET(HTTP)
                start_time = time.time()  #Start the timer to track how long it takes
                if url in self.cache:  #Checks if the url is in the cache
                    self.log(f"Cache hit for {url}") #If it it, log that it hit the cache
                    for response in self.cache[url]: #Go through the responses for that url
                        conn.sendall(response) #Send the response
                    cache_duration = time.time() - start_time #Gets how long it took to fetch from the cache
                    self.log(f"Cache response time for {url}: {cache_duration:.2f} seconds") #Logs how long it took
                else:
                    server_socket.sendall(request) #Sends the request to the webserver
                    self.http_connection(conn, url, server_socket)  #Handles the http connection
                    server_duration = time.time() - start_time #Gets how long it took the server to fetch the reponse
                    self.log(f"Server response time for {url}: {server_duration:.2f} seconds") #Logs how long it took
                    self.log(f"Added to cache: {url}") #Logs that it was added to the cache
            else:
                start_time = time.time()  #Start the timer to track the time
                self.https_connection(conn, server_socket) #Handles the http connection
                total_time = time.time() - start_time #Calculates how long
                self.log(f"{method} {url} handled in {total_time:.2f} seconds.") #Logs that the request was handled in so many seconds

        except Exception as e: #Error catching
            self.log(f"Error handling request: {e}")
        finally:
            conn.close() #When a client is finished, the connection will close

    def parse_message(self, message): #Parses the request to get vital info
        port = 80 #Default http port number
        lines = message.splitlines() #Splits the request into indexed lines

        if not lines or len(lines) < 1: #Checks that there are lines available
            raise ValueError("Request has no valid lines.") #Exception to know that the request had no lines

        first_line = lines[0] #The first line is the first line, this generally has the method, url and the http version
        parts = first_line.split(' ') #Splits the line up into these parts
        if len(parts) != 3: #Checks that there are 3 parts
            raise ValueError("Malformed request line") #Lets us know the request was malformed

        method, url, version = parts #Gets us the method and url

        host = None #Initialises host to null
        for line in lines[1:]: #Goes through the lines
            if line.lower().startswith("host:"): #Checks if the line starts with HOST: or host:
                host = line.split(' ')[1] #splits the line and makes the host whatever is after "host:"
                break #Exit loop

        if not host: #Checks if host is still null
            raise ValueError("Host header not found in request") #Raises exception if there is no host

        port_pos = host.find(":") #Finds out if the host has a colon in it, indicating a specific port
        if port_pos != -1: #Checks if there is a specific port
            port_str = host[port_pos + 1:] #If it has a specific port it takes the string after the colon as the port
            if port_str.isdigit(): #Checks if that string is the a number
                port = int(port_str) #If it is then the port we return is that string (converted to an int)
            else: 
                raise ValueError(f"Invalid port found: {port_str}") #If it isn't we raise an exception
            webserver = host[:port_pos] #The webserver we want to connect to will be the host minus the port and colon
        else:
            webserver = host #If there is no specified port, the webserver is just the host

        return method, url, webserver, port #Return this info

    def https_connection(self, conn, server_socket):
        conn.sendall(OK) #Sends OK message to client to let it know a connection was established
        conn.setblocking(0) #Makes it ok to send to client
        server_socket.setblocking(0) #Makes it ok to send to the webserver

        loop_timer = time.time()  #WIll be used to know when to stop connection

        while time.time() - loop_timer < 2: #Loop unitl it goes 2 seconds without receiving request or response
            try:
                request = conn.recv(MAX_DATA_SIZE) #Receives a max 4KB request 
                loop_timer = time.time() #Reset loop timer
                server_socket.sendall(request) #Sends the request to the server
            except socket.error: #If no request is made move on
                pass

            try:
                response = server_socket.recv(MAX_DATA_SIZE) #Receives a response from the server
                loop_timer = time.time() #Resets loop timer
                conn.sendall(response) #Send response to client
            except socket.error: #If no response then move on
                pass

    def http_connection(self, conn, url, server_socket): #Handles http connection
        self.cache[url] = []  #caches the url
        try:
            response = server_socket.recv(MAX_DATA_SIZE) #Gets the response from the webserver
            self.cache[url].append(response)  #Caches the response
            conn.sendall(response) #Sends the response to the client
        except socket.error: 
            self.log("Error with GET response") #Raise exception if error occurs
        self.log(f"GET {url} completed successfully.") #Log that the request was completed 


if __name__ == "__main__": #Main
    proxy = ProxyServer() #Sets up a proxy server
    proxy.root.mainloop() #Sets up the GUI