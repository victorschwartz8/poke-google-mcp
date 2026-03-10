import os
import io

from fastmcp import FastMCP
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

from auth import get_credentials

mcp = FastMCP(
    name="google-workspace",
    instructions=(
        "Use these tools to interact with Google Tasks and Google Drive. "
        "Use the Tasks tools (list_task_lists, list_tasks, create_task, complete_task, delete_task) "
        "when the user wants to manage their to-do lists and tasks. "
        "Use the Drive tools (list_files, get_file_info, read_file, create_file, search_files) "
        "when the user wants to find, read, or create files in Google Drive."
    ),
)


def _tasks_service():
    return build("tasks", "v1", credentials=get_credentials())


def _drive_service():
    return build("drive", "v3", credentials=get_credentials())


# ── Google Tasks ──────────────────────────────────────────────────────────────


@mcp.tool
def list_task_lists() -> str:
    """List all Google Tasks lists.

    Returns the name and ID of each task list.
    """
    service = _tasks_service()
    results = service.tasklists().list(maxResults=100).execute()
    items = results.get("items", [])

    if not items:
        return "No task lists found."

    lines = []
    for tl in items:
        lines.append(f"- {tl['title']}  (id: {tl['id']})")
    return "\n".join(lines)


@mcp.tool
def list_tasks(
    task_list_id: str,
    show_completed: bool = False,
) -> str:
    """List tasks in a Google Tasks list.

    Args:
        task_list_id: The ID of the task list (get from list_task_lists).
        show_completed: Whether to include completed tasks. Defaults to False.
    """
    service = _tasks_service()
    results = (
        service.tasks()
        .list(
            tasklist=task_list_id,
            maxResults=100,
            showCompleted=show_completed,
            showHidden=show_completed,
        )
        .execute()
    )
    items = results.get("items", [])

    if not items:
        return "No tasks found in this list."

    lines = []
    for task in items:
        status = "✓" if task.get("status") == "completed" else "○"
        line = f"{status} {task['title']}  (id: {task['id']})"
        if task.get("notes"):
            line += f"\n  Notes: {task['notes']}"
        if task.get("due"):
            line += f"\n  Due: {task['due']}"
        lines.append(line)
    return "\n".join(lines)


@mcp.tool
def create_task(
    task_list_id: str,
    title: str,
    notes: str | None = None,
    due: str | None = None,
) -> str:
    """Create a new task in a Google Tasks list.

    Args:
        task_list_id: The ID of the task list to add the task to.
        title: The title of the task.
        notes: Optional notes/description for the task.
        due: Optional due date in RFC 3339 format (e.g. 2025-12-31T00:00:00.000Z).
    """
    service = _tasks_service()
    body: dict = {"title": title}
    if notes:
        body["notes"] = notes
    if due:
        body["due"] = due

    task = service.tasks().insert(tasklist=task_list_id, body=body).execute()
    return f"Created task: {task['title']}  (id: {task['id']})"


@mcp.tool
def complete_task(task_list_id: str, task_id: str) -> str:
    """Mark a task as completed.

    Args:
        task_list_id: The ID of the task list containing the task.
        task_id: The ID of the task to complete.
    """
    service = _tasks_service()
    service.tasks().patch(
        tasklist=task_list_id,
        task=task_id,
        body={"status": "completed"},
    ).execute()
    return f"Task {task_id} marked as completed."


@mcp.tool
def delete_task(task_list_id: str, task_id: str) -> str:
    """Delete a task from a Google Tasks list.

    Args:
        task_list_id: The ID of the task list containing the task.
        task_id: The ID of the task to delete.
    """
    service = _tasks_service()
    service.tasks().delete(tasklist=task_list_id, task=task_id).execute()
    return f"Task {task_id} deleted."


# ── Google Drive ──────────────────────────────────────────────────────────────


@mcp.tool
def list_files(
    query: str | None = None,
    folder_id: str | None = None,
    page_size: int = 20,
) -> str:
    """List or search files in Google Drive.

    Args:
        query: Optional Drive API query string (e.g. "name contains 'report'").
        folder_id: Optional folder ID to list files from a specific folder.
        page_size: Number of files to return (default 20, max 100).
    """
    service = _drive_service()

    q_parts = []
    if query:
        q_parts.append(query)
    if folder_id:
        q_parts.append(f"'{folder_id}' in parents")
    q = " and ".join(q_parts) if q_parts else None

    results = (
        service.files()
        .list(
            q=q,
            pageSize=min(page_size, 100),
            fields="files(id, name, mimeType, modifiedTime, size)",
            orderBy="modifiedTime desc",
        )
        .execute()
    )
    files = results.get("files", [])

    if not files:
        return "No files found."

    lines = []
    for f in files:
        size = f.get("size", "")
        size_str = f"  ({_human_size(int(size))})" if size else ""
        lines.append(
            f"- {f['name']}{size_str}\n"
            f"  Type: {f['mimeType']}\n"
            f"  Modified: {f.get('modifiedTime', 'unknown')}\n"
            f"  ID: {f['id']}"
        )
    return "\n".join(lines)


def _human_size(num_bytes: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(num_bytes) < 1024:
            return f"{num_bytes:.0f} {unit}"
        num_bytes /= 1024
    return f"{num_bytes:.1f} TB"


@mcp.tool
def get_file_info(file_id: str) -> str:
    """Get detailed metadata about a Google Drive file.

    Args:
        file_id: The ID of the file.
    """
    service = _drive_service()
    f = (
        service.files()
        .get(
            fileId=file_id,
            fields="id, name, mimeType, modifiedTime, createdTime, size, owners, shared, webViewLink",
        )
        .execute()
    )

    owners = ", ".join(o.get("displayName", o.get("emailAddress", "unknown")) for o in f.get("owners", []))

    lines = [
        f"Name: {f['name']}",
        f"Type: {f['mimeType']}",
        f"Created: {f.get('createdTime', 'unknown')}",
        f"Modified: {f.get('modifiedTime', 'unknown')}",
        f"Owners: {owners}",
        f"Shared: {f.get('shared', False)}",
        f"Link: {f.get('webViewLink', 'N/A')}",
        f"ID: {f['id']}",
    ]
    if f.get("size"):
        lines.insert(2, f"Size: {_human_size(int(f['size']))}")

    return "\n".join(lines)


# Mapping of Google Workspace MIME types to plain-text export types
_EXPORT_MIME_MAP = {
    "application/vnd.google-apps.document": "text/plain",
    "application/vnd.google-apps.spreadsheet": "text/csv",
    "application/vnd.google-apps.presentation": "text/plain",
    "application/vnd.google-apps.drawing": "image/svg+xml",
}


@mcp.tool
def read_file(file_id: str) -> str:
    """Read the text content of a Google Drive file.

    Works with Google Docs (exported as plain text), Google Sheets (exported as CSV),
    and regular text files. Binary files will return an error message.

    Args:
        file_id: The ID of the file to read.
    """
    service = _drive_service()

    # Get file metadata to determine type
    meta = service.files().get(fileId=file_id, fields="name, mimeType").execute()
    mime = meta["mimeType"]

    # Google Workspace files need to be exported
    if mime in _EXPORT_MIME_MAP:
        export_mime = _EXPORT_MIME_MAP[mime]
        content = service.files().export(fileId=file_id, mimeType=export_mime).execute()
        if isinstance(content, bytes):
            return content.decode("utf-8")
        return content

    # Regular files — download content
    content = service.files().get_media(fileId=file_id).execute()
    if isinstance(content, bytes):
        try:
            return content.decode("utf-8")
        except UnicodeDecodeError:
            return f"Error: {meta['name']} is a binary file and cannot be displayed as text."
    return content


@mcp.tool
def create_file(
    name: str,
    content: str,
    mime_type: str = "text/plain",
    folder_id: str | None = None,
) -> str:
    """Create a new file in Google Drive.

    Args:
        name: The name of the file to create.
        content: The text content of the file.
        mime_type: The MIME type of the file (default: text/plain). Use
            application/vnd.google-apps.document to create a Google Doc.
        folder_id: Optional folder ID to create the file in.
    """
    service = _drive_service()

    file_metadata: dict = {"name": name}
    if folder_id:
        file_metadata["parents"] = [folder_id]

    # If creating a Google Doc, upload as plain text and let Google convert
    if mime_type == "application/vnd.google-apps.document":
        file_metadata["mimeType"] = mime_type
        upload_mime = "text/plain"
    else:
        file_metadata["mimeType"] = mime_type
        upload_mime = mime_type

    media = MediaIoBaseUpload(
        io.BytesIO(content.encode("utf-8")),
        mimetype=upload_mime,
        resumable=False,
    )

    f = (
        service.files()
        .create(body=file_metadata, media_body=media, fields="id, name, webViewLink")
        .execute()
    )

    link = f.get("webViewLink", "")
    link_str = f"\nLink: {link}" if link else ""
    return f"Created file: {f['name']}  (id: {f['id']}){link_str}"


@mcp.tool
def search_files(query: str) -> str:
    """Full-text search across Google Drive files.

    Searches file names and content. Returns matching files sorted by relevance.

    Args:
        query: The search query (searches both file names and content).
    """
    service = _drive_service()

    results = (
        service.files()
        .list(
            q=f"fullText contains '{query}'",
            pageSize=20,
            fields="files(id, name, mimeType, modifiedTime)",
            orderBy="modifiedTime desc",
        )
        .execute()
    )
    files = results.get("files", [])

    if not files:
        return f"No files matching '{query}'."

    lines = []
    for f in files:
        lines.append(
            f"- {f['name']}\n"
            f"  Type: {f['mimeType']}\n"
            f"  Modified: {f.get('modifiedTime', 'unknown')}\n"
            f"  ID: {f['id']}"
        )
    return "\n".join(lines)


# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port, path="/mcp")
