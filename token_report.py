import asyncio
import os
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorClient
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt

# --- Configuration ---
MONGO_DETAILS = "mongodb://localhost:27017"
DB_NAME = "sakhyam_db"
COLLECTION_NAME = "conversations_collection"

console = Console()

async def get_user_summaries(col):
    """Fetches a summary of all unique sessions."""
    pipeline = [
        {
            "$group": {
                "_id": "$session_id",
                "total_tokens": {"$sum": "$total_tokens"},
                "message_count": {"$sum": 1},
                "last_active": {"$max": "$timestamp"}
            }
        },
        {"$sort": {"total_tokens": -1}}  # Rank by highest spenders
    ]
    return await col.aggregate(pipeline).to_list(length=100)

async def get_session_history(col, session_id):
    """Fetches full conversation for a specific session."""
    return await col.find({"session_id": session_id}).sort("timestamp", 1).to_list(length=1000)

def display_summary_table(summaries):
    """Renders the dashboard table."""
    table = Table(title="[bold cyan]Sakhyam Token Usage Dashboard[/bold cyan]", show_header=True, header_style="bold magenta")
    table.add_column("#", style="dim", width=4)
    table.add_column("Session ID (Person)", width=36)
    table.add_column("Msgs", justify="right")
    table.add_column("Total Tokens", justify="right", style="green")
    table.add_column("Last Active", justify="right")

    for idx, s in enumerate(summaries, 1):
        last_active = s['last_active'].strftime("%Y-%m-%d %H:%M")
        table.add_row(
            str(idx),
            s['_id'],
            str(s['message_count']),
            f"{s['total_tokens']:,}",
            last_active
        )
    
    console.print(table)

async def view_details(col, session_id):
    """Displays detailed messages and token breakdown for a session."""
    history = await get_session_history(col, session_id)
    total_count = len(history)
    
    console.print(f"\n[bold yellow]Full History for Session:[/bold yellow] {session_id}")
    console.print(f"[dim]Found {total_count} total interactions[/dim]\n")
    
    grand_total = 0
    for idx, doc in enumerate(history, 1):
        timestamp = doc['timestamp'].strftime("%Y-%m-%d %H:%M:%S")
        user_query = doc.get('user_query', '(No query)')
        bot_res = doc.get('bot_response', '(No response)')
        
        # Check if token data exists
        sent = doc.get('tokens_sent')
        received = doc.get('tokens_received')
        total = doc.get('total_tokens', 0)
        summary_tokens = doc.get('summary_tokens', 0)
        summary_passed = doc.get('summary_passed', '')
        
        if sent is None or received is None:
            token_str = "[yellow]Legacy Message: No token data recorded[/yellow]"
        else:
            token_str = f"Tokens: Sent: {sent} | Received: {received} | Summary Tokens: {summary_tokens} | [bold]Interaction Total: {total}[/bold]"
            
        grand_total += total

        summary_block = f"\n[bold magenta]--- Context Summary Injected ({summary_tokens} tokens) ---[/bold magenta]\n[dim]{summary_passed}[/dim]\n" if summary_passed else ""

        # Create a panel for each interaction
        content = (
            f"[bold blue]User:[/bold blue] {user_query}\n"
            f"[bold green]Bot:[/bold green] {bot_res}\n"
            f"{summary_block}"
            f"\n[dim]{token_str}[/dim]"
        )
        console.print(Panel(content, title=f"[bold white]Interaction {idx}/{total_count}[/bold white] - {timestamp}", border_style="blue"))
        
        # Pause every 5 messages to prevent scrolling off screen
        if idx % 5 == 0 and idx < total_count:
            Prompt.ask("\n[blink]Press Enter to see next messages...[/blink]")

    console.print(f"\n[bold green]GRAND TOTAL TOKENS FOR THIS PERSON: {grand_total:,}[/bold green]\n")
    Prompt.ask("\nPress Enter to return to Dashboard")

async def main():
    client = AsyncIOMotorClient(MONGO_DETAILS)
    db = client[DB_NAME]
    col = db[COLLECTION_NAME]

    while True:
        console.clear()
        summaries = await get_user_summaries(col)
        
        if not summaries:
            console.print("[bold red]No conversation data found in MongoDB.[/bold red]")
            break

        display_summary_table(summaries)
        
        console.print("\n[bold cyan]Options:[/bold cyan]")
        console.print("1. Enter a [bold white]#[/bold white] to see full details of that person.")
        console.print("2. Type [bold white]'exit'[/bold white] to quit.")
        
        choice = Prompt.ask("\nYour choice")

        if choice.lower() == 'exit':
            break
        
        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(summaries):
                selected_session = summaries[idx]['_id']
                await view_details(col, selected_session)
            else:
                console.print("[bold red]Invalid number. Try again.[/bold red]")
        else:
            console.print("[bold red]Please enter a valid number or 'exit'.[/bold red]")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        console.print("\nExiting...")
