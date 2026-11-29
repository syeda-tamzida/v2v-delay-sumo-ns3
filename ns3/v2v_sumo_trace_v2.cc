// V2V delay and delivery experiments on a SUMO trace (version 2).
//
// Compared with v2v_sumo_trace.cc (the program behind data/ns3-output.csv), this version:
//   * logs every transmission as well as every reception, so packet delivery ratio (PDR) can be measured;
//   * records the received power that ns-3 itself measured (MonitorSnifferRx) instead of a Friis formula;
//   * can keep vehicles silent and out of range until they enter the SUMO network (--activeOnly=1);
//   * supports one broadcast safety message per vehicle (BSM style) as well as all-pairs unicast;
//   * takes the sending rate, packet size, transmit power and number of platoons from the command line.
//
// Input CSV columns: time,vehicle,x,y,speed  (vehicle IDs like "p3_2" = platoon 3, vehicle 2)
//
// Outputs (prefix set by --out):
//   <out>_tx.csv : time,sender,seq,receiver(-1 = broadcast),activeReceivers
//   <out>_rx.csv : time,sender,receiver,seq,distance,speedSender,speedReceiver,rxPowerDbm,delayMs

#include "ns3/core-module.h"
#include "ns3/network-module.h"
#include "ns3/mobility-module.h"
#include "ns3/wifi-module.h"
#include "ns3/internet-module.h"

#include <cmath>
#include <cstring>
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

using namespace ns3;

struct Entry
{
    double time;
    std::string veh;
    double x, y, speed;
};

static std::map<std::string, int> g_id;          // SUMO id -> node index
static std::vector<std::string> g_name;           // node index -> SUMO id
static std::vector<Vector> g_pos;
static std::vector<double> g_speed;
static std::vector<bool> g_active;
static std::vector<Ptr<Node>> g_node;
static std::map<std::pair<uint32_t, uint64_t>, double> g_rxPower; // (receiver node id, packet uid) -> dBm
static std::ofstream g_tx, g_rx;
static uint32_t g_seq = 0;
static uint32_t g_pktSize = 12;

static Vector
ParkingSpot(int i)
{
    // far from the network and from each other, so parked vehicles never hear anything
    return Vector(-1.0e6 - 5.0e3 * i, -1.0e6, 0);
}

static void
Move(int i, double x, double y, double speed)
{
    g_pos[i] = Vector(x, y, 0);
    g_speed[i] = speed;
    g_active[i] = true;
    g_node[i]->GetObject<MobilityModel>()->SetPosition(g_pos[i]);
}

static void
Deactivate(int i, bool park)
{
    g_active[i] = false;
    if (park)
    {
        g_pos[i] = ParkingSpot(i);
        g_node[i]->GetObject<MobilityModel>()->SetPosition(g_pos[i]);
    }
}

static void
Sniff(std::string context,
      Ptr<const Packet> p,
      uint16_t,
      WifiTxVector,
      MpduInfo,
      SignalNoiseDbm sn,
      uint16_t)
{
    // context: /NodeList/<n>/DeviceList/...
    uint32_t node = std::stoul(context.substr(10, context.find('/', 10) - 10));
    g_rxPower[{node, p->GetUid()}] = sn.signal;
}

static void
Receive(Ptr<Socket> sock)
{
    int r = sock->GetNode()->GetId();
    Ptr<Packet> p;
    Address from;
    while ((p = sock->RecvFrom(from)))
    {
        uint8_t buf[16];
        p->CopyData(buf, 16);
        uint64_t sentNs;
        int32_t s;
        uint32_t seq;
        std::memcpy(&sentNs, buf, 8);
        std::memcpy(&s, buf + 8, 4);
        std::memcpy(&seq, buf + 12, 4);
        double delayMs = (Simulator::Now().GetNanoSeconds() - (int64_t)sentNs) / 1.0e6;
        double d = CalculateDistance(g_pos[s], g_pos[r]);
        auto it = g_rxPower.find({(uint32_t)r, p->GetUid()});
        double pw = it == g_rxPower.end() ? NAN : it->second;
        if (it != g_rxPower.end())
        {
            g_rxPower.erase(it);
        }
        g_rx << Simulator::Now().GetSeconds() << ',' << s << ',' << r << ',' << seq << ',' << d << ','
             << g_speed[s] << ',' << g_speed[r] << ',' << pw << ',' << delayMs << '\n';
    }
}

static Ptr<Packet>
MakePacket(int s, uint32_t seq)
{
    std::vector<uint8_t> buf(std::max<uint32_t>(g_pktSize, 16), 0);
    uint64_t now = Simulator::Now().GetNanoSeconds();
    int32_t sid = s;
    std::memcpy(buf.data(), &now, 8);
    std::memcpy(buf.data() + 8, &sid, 4);
    std::memcpy(buf.data() + 12, &seq, 4);
    return Create<Packet>(buf.data(), buf.size());
}

int
main(int argc, char* argv[])
{
    std::string inputCsv = "sumo/fcd_trace.csv";
    std::string out = "run";
    std::string mode = "broadcast"; // or "unicast" (every vehicle -> every other vehicle)
    double rateHz = 10.0;
    double simTime = 100.0;
    bool activeOnly = true;
    int platoons = 6;
    double txPowerDbm = 16.0206; // ns-3 default
    uint32_t seed = 1;

    CommandLine cmd;
    cmd.AddValue("inputCsv", "SUMO trace CSV (time,vehicle,x,y,speed)", inputCsv);
    cmd.AddValue("out", "Output file prefix", out);
    cmd.AddValue("mode", "broadcast or unicast", mode);
    cmd.AddValue("rate", "Messages per second per vehicle (per pair in unicast mode)", rateHz);
    cmd.AddValue("simTime", "Simulated seconds", simTime);
    cmd.AddValue("activeOnly", "1 = vehicles transmit only while in the SUMO network", activeOnly);
    cmd.AddValue("platoons", "Use platoons p1..pN only", platoons);
    cmd.AddValue("packetSize", "Payload bytes (min 16)", g_pktSize);
    cmd.AddValue("txPower", "Transmit power (dBm)", txPowerDbm);
    cmd.AddValue("seed", "Random run number", seed);
    cmd.Parse(argc, argv);
    RngSeedManager::SetRun(seed);

    // ---- read trace ----
    std::vector<Entry> entries;
    std::ifstream f(inputCsv);
    NS_ABORT_MSG_IF(!f.is_open(), "Cannot open " << inputCsv);
    std::string line;
    std::getline(f, line);
    std::set<std::string> ids;
    while (std::getline(f, line))
    {
        std::stringstream ss(line);
        std::string t, v, x, y, sp;
        std::getline(ss, t, ',');
        std::getline(ss, v, ',');
        std::getline(ss, x, ',');
        std::getline(ss, y, ',');
        std::getline(ss, sp, ',');
        int p = std::stoi(v.substr(1, v.find('_') - 1));
        if (p > platoons)
        {
            continue;
        }
        entries.push_back({std::stod(t), v, std::stod(x), std::stod(y), std::stod(sp)});
        ids.insert(v);
    }
    for (auto& v : ids)
    {
        g_id[v] = g_name.size();
        g_name.push_back(v);
    }
    int n = g_name.size();
    g_pos.assign(n, Vector());
    g_speed.assign(n, 0.0);
    g_active.assign(n, false);

    NodeContainer nodes;
    nodes.Create(n);
    MobilityHelper mob;
    mob.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    mob.Install(nodes);
    for (int i = 0; i < n; i++)
    {
        g_node.push_back(nodes.Get(i));
        if (activeOnly)
        {
            g_pos[i] = ParkingSpot(i);
            g_node[i]->GetObject<MobilityModel>()->SetPosition(g_pos[i]);
        }
        else
        {
            g_active[i] = true; // original behaviour: everyone at (0,0) and talking from t = 0
        }
    }

    // schedule positions; mark vehicles that leave the trace as inactive
    std::map<std::string, double> lastSeen;
    for (auto& e : entries)
    {
        Simulator::Schedule(Seconds(e.time), &Move, g_id[e.veh], e.x, e.y, e.speed);
        lastSeen[e.veh] = std::max(lastSeen[e.veh], e.time);
    }
    for (auto& [v, t] : lastSeen)
    {
        if (t < simTime - 0.15)
        {
            Simulator::Schedule(Seconds(t + 0.1), &Deactivate, g_id[v], activeOnly);
        }
    }

    // ---- 802.11p radio (ns-3 defaults, as in the original program) ----
    WifiHelper wifi;
    wifi.SetStandard(WifiStandard::WIFI_STANDARD_80211p);
    YansWifiChannelHelper channel = YansWifiChannelHelper::Default();
    YansWifiPhyHelper phy;
    phy.SetChannel(channel.Create());
    phy.Set("TxPowerStart", DoubleValue(txPowerDbm));
    phy.Set("TxPowerEnd", DoubleValue(txPowerDbm));
    WifiMacHelper mac;
    mac.SetType("ns3::AdhocWifiMac");
    NetDeviceContainer devs = wifi.Install(phy, mac, nodes);
    InternetStackHelper inet;
    inet.Install(nodes);
    Ipv4AddressHelper ip;
    ip.SetBase("10.1.0.0", "255.255.0.0");
    Ipv4InterfaceContainer ifs = ip.Assign(devs);
    Config::Connect("/NodeList/*/DeviceList/*/$ns3::WifiNetDevice/Phy/MonitorSnifferRx",
                    MakeCallback(&Sniff));

    g_tx.open(out + "_tx.csv");
    g_rx.open(out + "_rx.csv");
    g_tx << "time,sender,seq,receiver,activeReceivers\n";
    g_rx << "time,sender,receiver,seq,distance,speedSender,speedReceiver,rxPowerDbm,delayMs\n";

    TypeId udp = UdpSocketFactory::GetTypeId();
    const uint16_t port = 9000;
    for (int i = 0; i < n; i++)
    {
        Ptr<Socket> rs = Socket::CreateSocket(nodes.Get(i), udp);
        rs->Bind(InetSocketAddress(Ipv4Address::GetAny(), port));
        rs->SetRecvCallback(MakeCallback(&Receive));
    }

    std::vector<Ptr<Socket>> bsock(n);
    std::map<std::pair<int, int>, Ptr<Socket>> usock;
    for (int s = 0; s < n; s++)
    {
        if (mode == "broadcast")
        {
            bsock[s] = Socket::CreateSocket(nodes.Get(s), udp);
            bsock[s]->SetAllowBroadcast(true);
            bsock[s]->Connect(InetSocketAddress(Ipv4Address("10.1.255.255"), port));
        }
        else
        {
            for (int r = 0; r < n; r++)
            {
                if (r == s)
                {
                    continue;
                }
                Ptr<Socket> so = Socket::CreateSocket(nodes.Get(s), udp);
                so->Connect(InetSocketAddress(ifs.GetAddress(r), port));
                usock[{s, r}] = so;
            }
        }
    }

    // each vehicle gets a random phase so messages are not perfectly synchronised
    Ptr<UniformRandomVariable> u = CreateObject<UniformRandomVariable>();
    double period = 1.0 / rateHz;
    for (int s = 0; s < n; s++)
    {
        double phase = u->GetValue(0.0, period);
        for (double t = phase + period; t < simTime; t += period)
        {
            Simulator::Schedule(Seconds(t), [s, n, &bsock, &usock, &mode]() {
                if (!g_active[s])
                {
                    return;
                }
                int activeOthers = 0;
                for (int r = 0; r < n; r++)
                {
                    activeOthers += (r != s && g_active[r]);
                }
                if (mode == "broadcast")
                {
                    uint32_t seq = g_seq++;
                    g_tx << Simulator::Now().GetSeconds() << ',' << s << ',' << seq << ",-1,"
                         << activeOthers << '\n';
                    bsock[s]->Send(MakePacket(s, seq));
                }
                else
                {
                    for (int r = 0; r < n; r++)
                    {
                        if (r == s || !g_active[r])
                        {
                            continue;
                        }
                        uint32_t seq = g_seq++;
                        g_tx << Simulator::Now().GetSeconds() << ',' << s << ',' << seq << ',' << r << ",1\n";
                        usock[{s, r}]->Send(MakePacket(s, seq));
                    }
                }
            });
        }
    }

    Simulator::Stop(Seconds(simTime + 2.0)); // let queued packets drain
    Simulator::Run();
    Simulator::Destroy();
    g_tx.close();
    g_rx.close();

    std::ofstream ids_out(out + "_vehicles.csv");
    ids_out << "node,vehicle\n";
    for (int i = 0; i < n; i++)
    {
        ids_out << i << ',' << g_name[i] << '\n';
    }
    return 0;
}
