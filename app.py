from flask import Flask, render_template, request, redirect, url_for, jsonify, send_file, send_from_directory
import os
import sqlite3
from datetime import datetime
import subprocess
from urllib.parse import urlparse
from pathlib import Path

app = Flask(__name__)
app.secret_key = 'super_secret_key'

# Save to system Downloads folder
DOWNLOAD_DIR = str(Path.home() / "Downloads")

# Initialize SQLite DB
def init_db():
    with sqlite3.connect('downloads.db') as conn:
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS downloads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                filename TEXT,
                url TEXT,
                date TEXT
            )
        ''')
        conn.commit()

# Add download entry to DB
def add_to_history(title, filename, url):
    with sqlite3.connect('downloads.db') as conn:
        c = conn.cursor()
        c.execute('INSERT INTO downloads (title, filename, url, date) VALUES (?, ?, ?, ?)',
                  (title, filename, url, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        conn.commit()

# Get all history
def get_history():
    with sqlite3.connect('downloads.db') as conn:
        c = conn.cursor()
        c.execute('SELECT title, filename, url, date FROM downloads ORDER BY id DESC')
        return c.fetchall()

# Clear history
def clear_history():
    with sqlite3.connect('downloads.db') as conn:
        c = conn.cursor()
        c.execute('DELETE FROM downloads')
        conn.commit()

# Check YouTube URL validity
def is_valid_youtube_url(url):
    try:
        parsed = urlparse(url)
        return 'youtube.com' in parsed.netloc or 'youtu.be' in parsed.netloc
    except:
        return False

# App routes
@app.route('/')
def index():
    history = get_history()
    return render_template('index.html', history=history)

@app.route('/download', methods=['POST'])
def download():
    url = request.form.get('url')

    if not url or not is_valid_youtube_url(url):
        return jsonify({'success': False, 'error': 'Invalid YouTube URL'})

    try:
        output_template = os.path.join(DOWNLOAD_DIR, '%(title)s.%(ext)s')

        # Snapshot files before download
        before_files = set(os.listdir(DOWNLOAD_DIR))

        # Download the video
        result = subprocess.run(
            ['python', '-m', 'yt_dlp', '-o', output_template, '-f', 'mp4', url],
            capture_output=True,
            text=True
        )

        if result.returncode != 0:
            return jsonify({'success': False, 'error': result.stderr})

        # Snapshot files after download
        after_files = set(os.listdir(DOWNLOAD_DIR))
        new_files = list(after_files - before_files)

        if not new_files:
            return jsonify({'success': False, 'error': 'Download complete, but file not found.'})

        # Pick the most recent file in case of multiple
        new_files_full_paths = [os.path.join(DOWNLOAD_DIR, f) for f in new_files]
        newest_file = max(new_files_full_paths, key=os.path.getctime)
        filename = os.path.basename(newest_file)

        title = os.path.splitext(filename)[0]
        add_to_history(title, filename, url)

        return jsonify({'success': True, 'filename': filename})

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/downloaded-video')
def downloaded_video():
    filename = request.args.get('filename')
    file_path = os.path.join(DOWNLOAD_DIR, filename)

    if os.path.exists(file_path):
        return send_file(file_path, as_attachment=True)
    return "File not found", 404

@app.route('/downloaded-video/<path:filename>')
def serve_downloaded_video(filename):
    try:
        return send_from_directory(DOWNLOAD_DIR, filename, as_attachment=True)
    except FileNotFoundError:
        return f"File '{filename}' not found in Downloads folder.", 404

@app.route('/clear', methods=['POST'])
def clear():
    clear_history()
    return redirect(url_for('index'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)