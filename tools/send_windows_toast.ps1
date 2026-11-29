param(
    [Parameter(Mandatory = $true)][string]$Title,
    [Parameter(Mandatory = $true)][string]$Body
)

$ErrorActionPreference = "Stop"
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom, ContentType = WindowsRuntime] > $null

$escapedTitle = [System.Security.SecurityElement]::Escape($Title)
$escapedBody = [System.Security.SecurityElement]::Escape($Body)
$xml = [Windows.Data.Xml.Dom.XmlDocument]::new()
$xml.LoadXml(
    "<toast><visual><binding template='ToastGeneric'>" +
    "<text>$escapedTitle</text><text>$escapedBody</text>" +
    "</binding></visual><audio silent='false'/></toast>"
)
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
$appId = "Microsoft.PowerShell_8wekyb3d8bbwe!App"
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
